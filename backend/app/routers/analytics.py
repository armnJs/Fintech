from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Case, FieldLog, LearningEvent, Nudge, Payment, PromiseToPay, User
from app.security import get_current_user, require_roles, write_audit_log
from app.services.scoring import get_or_create_config

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

CITY_COORDS = {
    "Mumbai": (19.0760, 72.8777),
    "Pune": (18.5204, 73.8567),
    "Bengaluru": (12.9716, 77.5946),
    "Chennai": (13.0827, 80.2707),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Jaipur": (26.9124, 75.7873),
    "Ahmedabad": (23.0225, 72.5714),
}


@router.get("/overview")
def get_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Case)
    if current_user.role == "AGENT":
        q = q.filter(Case.assigned_agent_id == current_user.id)
    cases = q.all()

    case_ids = {c.id for c in cases}
    confirmed_payments = (
        db.query(Payment)
        .filter(Payment.status == "CONFIRMED", Payment.case_id.in_(case_ids) if case_ids else False)
        .all()
        if case_ids
        else []
    )
    recovered_amount = round(sum(p.amount for p in confirmed_payments), 2)
    outstanding_amount = round(sum(c.overdue_amount for c in cases), 2)
    total_portfolio = round(recovered_amount + outstanding_amount, 2)
    collection_rate = round((recovered_amount / total_portfolio) * 100, 1) if total_portfolio > 0 else 0.0

    # Ageing buckets
    ageing_map = {"1-30": {"bucket": "1-30", "cases": 0, "amount": 0.0},
                  "31-60": {"bucket": "31-60", "cases": 0, "amount": 0.0},
                  "61-90": {"bucket": "61-90", "cases": 0, "amount": 0.0},
                  "90+": {"bucket": "90+", "cases": 0, "amount": 0.0}}
    for c in cases:
        b = ageing_map.get(c.dpd_bucket)
        if b:
            b["cases"] += 1
            b["amount"] = round(b["amount"] + c.overdue_amount, 2)

    # Cost per recovery (transparent unit-economics model from real activity counts)
    field_visits = db.query(FieldLog).filter(FieldLog.visit_type == "FIELD_VISIT").count()
    sent_nudges = db.query(Nudge).filter(Nudge.status == "SENT").count()
    total_ops_cost = field_visits * 320.0 + sent_nudges * 2.5
    confirmed_count = len(confirmed_payments)
    cost_per_recovery = round(total_ops_cost / max(confirmed_count, 1), 2)

    field_cases = sum(1 for c in cases if c.channel == "FIELD_AGENT")
    digital_cases = sum(1 for c in cases if c.channel == "DIGITAL_SELF_CURE")
    default_cases = sum(1 for c in cases if c.is_default)
    escalated_cases = sum(1 for c in cases if c.status == "ESCALATED")
    disputed_cases = sum(1 for c in cases if c.status == "DISPUTED")
    broken_ptps = db.query(PromiseToPay).filter(PromiseToPay.status == "BROKEN").count()

    return {
        "role": current_user.role,
        "total_cases": len(cases),
        "paid_cases": sum(1 for c in cases if c.status in ("PAID", "CLOSED")),
        "default_cases": default_cases,
        "escalated_cases": escalated_cases,
        "disputed_cases": disputed_cases,
        "broken_ptps": broken_ptps,
        "field_channel_cases": field_cases,
        "digital_channel_cases": digital_cases,
        "recovered_amount": recovered_amount,
        "outstanding_amount": outstanding_amount,
        "collection_rate_pct": collection_rate,
        "cost_per_recovery_inr": cost_per_recovery,
        "field_visit_count": field_visits,
        "nudges_sent_count": sent_nudges,
        "ageing_buckets": list(ageing_map.values()),
    }


@router.get("/sentiment-geo")
def get_sentiment_geo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cases = db.query(Case).all()
    by_city = defaultdict(lambda: {"city": "", "state": "", "positive": 0, "neutral": 0, "negative": 0, "scores": [], "cases": 0})
    by_state = defaultdict(lambda: {"state": "", "positive": 0, "neutral": 0, "negative": 0, "scores": [], "cases": 0})

    for c in cases:
        ck = (c.city, c.state)
        by_city[ck]["city"] = c.city
        by_city[ck]["state"] = c.state
        by_city[ck]["cases"] += 1
        by_city[ck][c.sentiment_label.lower()] += 1
        by_city[ck]["scores"].append(c.sentiment_score)

        by_state[c.state]["state"] = c.state
        by_state[c.state]["cases"] += 1
        by_state[c.state][c.sentiment_label.lower()] += 1
        by_state[c.state]["scores"].append(c.sentiment_score)

    def summarize(bucket: dict) -> dict:
        avg = round(sum(bucket["scores"]) / max(len(bucket["scores"]), 1), 3)
        mood = "POSITIVE" if avg >= 0.15 else ("NEGATIVE" if avg <= -0.15 else "NEUTRAL")
        out = {k: v for k, v in bucket.items() if k != "scores"}
        out["avg_score"] = avg
        out["overall_mood"] = mood
        return out

    city_list = []
    for data in by_city.values():
        s = summarize(data)
        lat, lng = CITY_COORDS.get(s["city"], (20.5937, 78.9629))
        s["lat"] = lat
        s["lng"] = lng
        city_list.append(s)

    state_list = sorted([summarize(d) for d in by_state.values()], key=lambda x: x["cases"], reverse=True)
    return {
        "cities": sorted(city_list, key=lambda x: x["cases"], reverse=True),
        "states": state_list,
    }


@router.get("/leaderboard")
def get_agent_leaderboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Strictly backed by real database records (no fabricated rankings)."""
    agents = db.query(User).filter(User.role == "AGENT", User.active.is_(True)).all()
    board = []
    for agent in agents:
        assigned = db.query(Case).filter(Case.assigned_agent_id == agent.id).all()
        case_ids = [c.id for c in assigned]
        paid_cases = sum(1 for c in assigned if c.status in ("PAID", "CLOSED"))
        recovered = 0.0
        if case_ids:
            pays = (
                db.query(Payment)
                .filter(Payment.case_id.in_(case_ids), Payment.status == "CONFIRMED")
                .all()
            )
            recovered = round(sum(p.amount for p in pays), 2)

        visits = db.query(FieldLog).filter(FieldLog.agent_id == agent.id).count()
        ptps_kept = db.query(PromiseToPay).filter(PromiseToPay.agent_id == agent.id, PromiseToPay.status == "KEPT").count()
        ptps_total = db.query(PromiseToPay).filter(PromiseToPay.agent_id == agent.id).count()
        resolution_rate = round((paid_cases / max(len(assigned), 1)) * 100, 1)

        board.append({
            "agent_id": agent.id,
            "name": agent.name,
            "region_city": agent.region_city,
            "assigned_cases": len(assigned),
            "paid_cases": paid_cases,
            "recovered_amount": recovered,
            "field_checkins": visits,
            "ptps_kept": ptps_kept,
            "ptps_total": ptps_total,
            "resolution_rate_pct": resolution_rate,
            "performance_score": agent.performance_score,
        })

    board.sort(key=lambda x: (x["recovered_amount"], x["paid_cases"], x["field_checkins"]), reverse=True)
    for rank, item in enumerate(board, start=1):
        item["rank"] = rank
    return board


@router.get("/field-map")
def get_field_activity_map(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = (
        db.query(FieldLog, Case, User)
        .join(Case, FieldLog.case_id == Case.id)
        .join(User, FieldLog.agent_id == User.id)
        .filter(FieldLog.gps_lat.isnot(None), FieldLog.gps_lng.isnot(None))
    )
    if current_user.role == "AGENT":
        q = q.filter(FieldLog.agent_id == current_user.id)

    rows = q.order_by(FieldLog.checked_in_at.desc()).limit(50).all()
    return [
        {
            "log_id": log.id,
            "case_id": case.id,
            "account_no": case.account_no,
            "borrower_name": case.borrower_name,
            "city": case.city,
            "agent_name": user.name,
            "visit_type": log.visit_type,
            "gps_lat": log.gps_lat,
            "gps_lng": log.gps_lng,
            "checked_in_at": log.checked_in_at,
            "note_text": log.note_text,
            "sentiment_label": log.sentiment_label,
            "synced_from_offline": log.synced_from_offline,
        }
        for log, case, user in rows
    ]


@router.get("/learning")
def get_learning_loop(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    config = get_or_create_config(db)
    events = db.query(LearningEvent).order_by(LearningEvent.created_at.desc()).limit(30).all()
    return {
        "current_weights": config.risk_weights,
        "events": [
            {
                "id": e.id,
                "case_id": e.case_id,
                "outcome_type": e.outcome_type,
                "previous_weights": e.previous_weights,
                "new_weights": e.new_weights,
                "delta_summary": e.delta_summary,
                "manager_reviewed": e.manager_reviewed,
                "created_at": e.created_at,
            }
            for e in events
        ],
    }


@router.post("/learning/{event_id}/review")
def mark_learning_reviewed(
    event_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR")),
):
    event = db.query(LearningEvent).filter(LearningEvent.id == event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Learning event not found")
    event.manager_reviewed = True
    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="LEARNING_EVENT_APPROVED",
        case_id=event.case_id,
        old_state={"manager_reviewed": False},
        new_state={"manager_reviewed": True, "event_id": event.id},
    )
    db.commit()
    return {"id": event.id, "manager_reviewed": True}
