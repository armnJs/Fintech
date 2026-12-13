from collections import defaultdict
from typing import Any

from sqlalchemy.orm import Session

from app.models import Case, FieldLog, Nudge, Payment

FIELD_VISIT_COST_INR = 250.0
DIGITAL_NUDGE_COST_INR = 5.0


def compute_portfolio_rollups(db: Session) -> dict[str, Any]:
    """Compute portfolio-level collection rate, ageing buckets, cost per recovery, and geo sentiment rollups."""
    cases = db.query(Case).all()
    payments = db.query(Payment).all()
    field_log_count = db.query(FieldLog).count()
    nudge_count = db.query(Nudge).count()

    total_overdue = round(sum(c.overdue_amount for c in cases), 2)
    total_collected = round(sum(p.amount for p in payments), 2)
    denominator = total_overdue + total_collected
    collection_rate = round((total_collected / denominator) if denominator > 0 else 0.0, 4)

    ageing_buckets: dict[str, dict[str, Any]] = {
        "1-30": {"count": 0, "overdue_amount": 0.0},
        "31-60": {"count": 0, "overdue_amount": 0.0},
        "61-90": {"count": 0, "overdue_amount": 0.0},
        "90+": {"count": 0, "overdue_amount": 0.0},
    }
    sentiment_map: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"POSITIVE": 0, "NEUTRAL": 0, "NEGATIVE": 0, "total": 0}
    )

    recovered_cases = 0
    for c in cases:
        bucket = c.dpd_bucket if c.dpd_bucket in ageing_buckets else "90+"
        ageing_buckets[bucket]["count"] += 1
        ageing_buckets[bucket]["overdue_amount"] = round(
            ageing_buckets[bucket]["overdue_amount"] + c.overdue_amount, 2
        )

        if c.status in ("PAID", "CLOSED"):
            recovered_cases += 1

        label = (c.sentiment_label or "NEUTRAL").upper()
        if label not in ("POSITIVE", "NEUTRAL", "NEGATIVE"):
            label = "NEUTRAL"
        geo_key = (c.state, c.city)
        sentiment_map[geo_key][label] += 1
        sentiment_map[geo_key]["total"] += 1

    total_cost = round(
        field_log_count * FIELD_VISIT_COST_INR + nudge_count * DIGITAL_NUDGE_COST_INR,
        2,
    )
    cost_per_recovery = round(total_cost / recovered_cases, 2) if recovered_cases > 0 else 0.0

    sentiment_rollups = [
        {
            "state": state,
            "city": city,
            **counts,
        }
        for (state, city), counts in sorted(sentiment_map.items())
    ]

    return {
        "total_cases": len(cases),
        "recovered_cases": recovered_cases,
        "total_overdue": total_overdue,
        "total_collected": total_collected,
        "collection_rate": collection_rate,
        "ageing_buckets": ageing_buckets,
        "total_operational_cost": total_cost,
        "cost_per_recovery": cost_per_recovery,
        "sentiment_rollups": sentiment_rollups,
    }
