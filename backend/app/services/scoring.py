from typing import Optional
from sqlalchemy.orm import Session

from app.models import Case, LearningEvent, PromiseToPay, SystemConfig
from app.security import write_audit_log


DEFAULT_WEIGHTS = {
    "dpd": 0.35,
    "missed_emis": 0.25,
    "overdue_amount": 0.20,
    "broken_ptps": 0.15,
    "negative_sentiment": 0.05,
}


def compute_dpd_bucket(dpd: int) -> str:
    if dpd <= 30:
        return "1-30"
    if dpd <= 60:
        return "31-60"
    if dpd <= 90:
        return "61-90"
    return "90+"


def get_or_create_config(db: Session) -> SystemConfig:
    config = db.query(SystemConfig).filter(SystemConfig.id == 1).first()
    if not config:
        config = SystemConfig(id=1, risk_weights=dict(DEFAULT_WEIGHTS))
        db.add(config)
        db.flush()
    return config


def score_case(
    *,
    dpd: int,
    missed_emis: int,
    overdue_amount: float,
    broken_ptps: int,
    sentiment_label: str,
    status: str,
    config: SystemConfig,
) -> dict:
    """Compute an explainable 0-100 risk score, default flag, channel, and next-best action."""
    weights = config.risk_weights or DEFAULT_WEIGHTS

    dpd_norm = min(dpd / 120.0, 1.0)
    emi_norm = min(missed_emis / max(config.default_emi_threshold + 2, 5), 1.0)
    amt_norm = min(overdue_amount / 150000.0, 1.0)
    ptp_norm = min(broken_ptps / 2.0, 1.0)
    sent_norm = 1.0 if sentiment_label == "NEGATIVE" else (0.4 if sentiment_label == "NEUTRAL" else 0.0)

    c_dpd = round(dpd_norm * weights.get("dpd", 0.35) * 100, 1)
    c_emi = round(emi_norm * weights.get("missed_emis", 0.25) * 100, 1)
    c_amt = round(amt_norm * weights.get("overdue_amount", 0.20) * 100, 1)
    c_ptp = round(ptp_norm * weights.get("broken_ptps", 0.15) * 100, 1)
    c_sent = round(sent_norm * weights.get("negative_sentiment", 0.05) * 100, 1)

    total = round(min(100.0, max(5.0, c_dpd + c_emi + c_amt + c_ptp + c_sent)), 1)

    reasons = []
    if dpd > 0:
        reasons.append(f"DPD {dpd} days ({compute_dpd_bucket(dpd)} bucket) -> +{c_dpd} pts")
    if missed_emis >= config.default_emi_threshold:
        reasons.append(
            f"{missed_emis} missed EMIs (>= threshold {config.default_emi_threshold}, DEFAULT) -> +{c_emi} pts"
        )
    elif missed_emis > 0:
        reasons.append(f"{missed_emis} missed EMI(s) -> +{c_emi} pts")
    if overdue_amount > 0:
        reasons.append(f"Overdue Rs.{overdue_amount:,.0f} -> +{c_amt} pts")
    if broken_ptps > 0:
        reasons.append(f"{broken_ptps} broken Promise(s)-to-Pay -> +{c_ptp} pts")
    if sentiment_label == "NEGATIVE":
        reasons.append(f"Negative borrower sentiment -> +{c_sent} pts")
    elif sentiment_label == "POSITIVE":
        reasons.append("Positive borrower repayment intent (+0 pts risk)")

    is_default = missed_emis >= config.default_emi_threshold

    if total >= 70:
        risk_tier = "CRITICAL"
    elif total >= 50:
        risk_tier = "HIGH"
    elif total >= 30:
        risk_tier = "MEDIUM"
    else:
        risk_tier = "LOW"

    channel = "FIELD_AGENT" if (total >= 50 or dpd > 30 or is_default or broken_ptps > 0) else "DIGITAL_SELF_CURE"

    if status in ("PAID", "CLOSED"):
        next_best_action = "Closed — archive digital receipt"
    elif status == "DISPUTED":
        next_best_action = "Route to L1 Manager for dispute resolution"
    elif broken_ptps > 0 or status == "ESCALATED":
        next_best_action = "Immediate L1/Field escalation — broken PTP follow-up"
    elif channel == "FIELD_AGENT" and is_default:
        next_best_action = "Priority doorstep visit + restructure / on-spot UPI capture"
    elif channel == "FIELD_AGENT":
        next_best_action = "Schedule field visit & capture borrower statement"
    elif sentiment_label == "POSITIVE":
        next_best_action = "Send WhatsApp payment link (high self-cure propensity)"
    else:
        next_best_action = "Send automated SMS/WhatsApp reminder within permitted hours"

    return {
        "dpd_bucket": compute_dpd_bucket(dpd),
        "risk_score": total,
        "risk_tier": risk_tier,
        "risk_reasons": reasons,
        "is_default": is_default,
        "channel": channel,
        "next_best_action": next_best_action,
    }


def refresh_case_score(db: Session, case: Case, config: Optional[SystemConfig] = None) -> Case:
    if config is None:
        config = get_or_create_config(db)
    broken_count = (
        db.query(PromiseToPay)
        .filter(PromiseToPay.case_id == case.id, PromiseToPay.status == "BROKEN")
        .count()
    )
    res = score_case(
        dpd=case.dpd,
        missed_emis=case.missed_emis,
        overdue_amount=case.overdue_amount,
        broken_ptps=broken_count,
        sentiment_label=case.sentiment_label,
        status=case.status,
        config=config,
    )
    case.dpd_bucket = res["dpd_bucket"]
    case.risk_score = res["risk_score"]
    case.risk_tier = res["risk_tier"]
    case.risk_reasons = res["risk_reasons"]
    case.is_default = res["is_default"]
    case.channel = res["channel"]
    case.next_best_action = res["next_best_action"]
    return case


def apply_learning_outcome(db: Session, *, case: Case, outcome_type: str) -> LearningEvent:
    """Adjust risk weights transparently when a payment clears or a PTP breaks, then re-score active cases."""
    config = get_or_create_config(db)
    prev = dict(config.risk_weights or DEFAULT_WEIGHTS)
    new_w = dict(prev)

    if outcome_type == "PTP_BROKEN":
        new_w["broken_ptps"] = round(min(0.30, new_w.get("broken_ptps", 0.15) + 0.02), 4)
        new_w["dpd"] = round(max(0.20, new_w.get("dpd", 0.35) - 0.02), 4)
        summary = (
            f"Broken PTP on {case.account_no} (DPD {case.dpd}): increased broken_ptps weight "
            f"{prev.get('broken_ptps')} -> {new_w['broken_ptps']} and shifted dpd {prev.get('dpd')} -> {new_w['dpd']}."
        )
    elif outcome_type == "PAYMENT_CONFIRMED":
        if case.channel == "DIGITAL_SELF_CURE":
            new_w["negative_sentiment"] = round(min(0.12, new_w.get("negative_sentiment", 0.05) + 0.01), 4)
            new_w["overdue_amount"] = round(max(0.12, new_w.get("overdue_amount", 0.20) - 0.01), 4)
            summary = (
                f"Digital self-cure cleared on {case.account_no}: boosted sentiment signal "
                f"{prev.get('negative_sentiment')} -> {new_w['negative_sentiment']}."
            )
        else:
            new_w["missed_emis"] = round(min(0.35, new_w.get("missed_emis", 0.25) + 0.01), 4)
            new_w["overdue_amount"] = round(max(0.12, new_w.get("overdue_amount", 0.20) - 0.01), 4)
            summary = (
                f"Field recovery confirmed on {case.account_no}: tuned missed_emis weight "
                f"{prev.get('missed_emis')} -> {new_w['missed_emis']}."
            )
    else:
        summary = f"Recorded outcome {outcome_type} on {case.account_no}; weights held steady."

    # Normalize exactly to 1.0
    total = sum(new_w.values()) or 1.0
    new_w = {k: round(v / total, 4) for k, v in new_w.items()}
    config.risk_weights = new_w

    event = LearningEvent(
        case_id=case.id,
        outcome_type=outcome_type,
        previous_weights=prev,
        new_weights=new_w,
        delta_summary=summary,
        manager_reviewed=False,
    )
    db.add(event)

    # Re-score open cases with updated weights
    active_cases = db.query(Case).filter(Case.status.notin_(["PAID", "CLOSED"])).all()
    for active_case in active_cases:
        refresh_case_score(db, active_case, config)

    write_audit_log(
        db,
        actor=None,
        actor_role="SYSTEM",
        action="LEARNING_LOOP_UPDATE",
        case_id=case.id,
        old_state={"risk_weights": prev},
        new_state={"risk_weights": new_w, "summary": summary},
    )
    return event
