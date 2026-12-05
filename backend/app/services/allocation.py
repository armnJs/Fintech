from typing import Optional
from sqlalchemy.orm import Session

from app.models import Case, User


def pick_best_agent(
    db: Session,
    *,
    pincode: str,
    city: str,
    state: str,
    dpd_bucket: str,
    risk_score: float,
) -> Optional[User]:
    """Allocate a field case by pin code proximity, DPD bucket expertise, performance, and workload balance."""
    agents = db.query(User).filter(User.role == "AGENT", User.active.is_(True)).all()
    if not agents:
        return None

    open_counts = {}
    active_cases = (
        db.query(Case.assigned_agent_id)
        .filter(Case.assigned_agent_id.isnot(None), Case.status.notin_(["PAID", "CLOSED"]))
        .all()
    )
    for (agent_id,) in active_cases:
        open_counts[agent_id] = open_counts.get(agent_id, 0) + 1

    def rank_agent(agent: User) -> tuple:
        pincodes = agent.pincodes or []
        buckets = agent.dpd_buckets or []

        exact_pin = 1 if pincode in pincodes else 0
        pin_prefix = 1 if any(p[:3] == pincode[:3] for p in pincodes) else 0
        same_city = 1 if (agent.region_city or "").lower() == city.lower() else 0
        same_state = 1 if (agent.region_state or "").lower() == state.lower() else 0
        bucket_match = 1 if dpd_bucket in buckets else 0
        workload = open_counts.get(agent.id, 0)

        # For high-risk cases (>=70), prioritize performance strongly alongside proximity & workload
        perf_component = agent.performance_score * (1.2 if risk_score >= 70 else 0.8)

        score = (
            exact_pin * 1000
            + pin_prefix * 400
            + same_city * 250
            + same_state * 100
            + bucket_match * 150
            + perf_component
            - workload * 35
        )
        return (score, -workload, agent.performance_score)

    return max(agents, key=rank_agent)
