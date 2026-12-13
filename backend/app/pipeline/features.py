from typing import Any, Iterable

from app.models import Case, SystemConfig
from app.services.scoring import score_case


def _map_channel(raw_channel: str) -> str:
    if raw_channel in ("FIELD", "FIELD_AGENT"):
        return "FIELD"
    return "DIGITAL"


def run_scoring_and_routing_pipeline(
    cases: Iterable[Any],
    config: SystemConfig,
) -> list[dict[str, Any]]:
    """Extract features and compute risk_score, risk_reasons, is_default, and channel (FIELD / DIGITAL)."""
    results: list[dict[str, Any]] = []

    for item in cases:
        is_model = isinstance(item, Case)
        dpd = item.dpd if is_model else int(item.get("dpd", 0))
        missed_emis = item.missed_emis if is_model else int(item.get("missed_emis", 1))
        overdue_amount = item.overdue_amount if is_model else float(item.get("overdue_amount", 0.0))
        sentiment_label = item.sentiment_label if is_model else str(item.get("sentiment_label", "NEUTRAL"))
        status = item.status if is_model else str(item.get("status", "OPEN"))
        broken_ptps = (
            sum(1 for p in item.promises if p.status == "BROKEN")
            if is_model and item.promises is not None
            else int(item.get("broken_ptps", 0) if not is_model else 0)
        )

        scored = score_case(
            dpd=dpd,
            missed_emis=missed_emis,
            overdue_amount=overdue_amount,
            broken_ptps=broken_ptps,
            sentiment_label=sentiment_label,
            status=status,
            config=config,
        )
        channel = _map_channel(scored["channel"])

        if is_model:
            item.risk_score = scored["risk_score"]
            item.risk_tier = scored["risk_tier"]
            item.risk_reasons = scored["risk_reasons"]
            item.next_best_action = scored["next_best_action"]
            item.is_default = scored["is_default"]
            item.channel = scored["channel"]

        results.append(
            {
                "case_id": item.id if is_model else item.get("id"),
                "account_no": item.account_no if is_model else item.get("account_no"),
                "risk_score": scored["risk_score"],
                "risk_tier": scored["risk_tier"],
                "risk_reasons": scored["risk_reasons"],
                "is_default": scored["is_default"],
                "channel": channel,
                "next_best_action": scored["next_best_action"],
            }
        )

    return results
