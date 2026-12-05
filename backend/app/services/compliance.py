from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from sqlalchemy.orm import Session

from app.models import Case, Nudge, SystemConfig, User
from app.security import write_audit_log
from app.services.scoring import get_or_create_config


IST = timezone(timedelta(hours=5, minutes=30))


def get_effective_hour(config: SystemConfig) -> int:
    if config.simulated_hour_override is not None:
        return int(config.simulated_hour_override) % 24
    return datetime.now(IST).hour


def is_within_quiet_hours(hour: int, quiet_start: int, quiet_end: int) -> bool:
    """Quiet hours e.g. 19 to 8 means [19..23] and [0..7] are quiet."""
    if quiet_start == quiet_end:
        return False
    if quiet_start > quiet_end:
        return hour >= quiet_start or hour < quiet_end
    return quiet_start <= hour < quiet_end


def check_nudge_compliance(db: Session, case: Case, config: Optional[SystemConfig] = None) -> Tuple[bool, Optional[str]]:
    if config is None:
        config = get_or_create_config(db)

    if case.status in ("PAID", "CLOSED"):
        return False, f"Case is already {case.status}; outreach suppressed."

    if case.status == "DISPUTED":
        return False, "Case is under active DISPUTED freeze; fair-practice hold enforced."

    current_hour = get_effective_hour(config)
    if is_within_quiet_hours(current_hour, config.quiet_start_hour, config.quiet_end_hour):
        return (
            False,
            f"Blocked by Quiet Hours policy ({config.quiet_start_hour:02d}:00–{config.quiet_end_hour:02d}:00 IST; current hour {current_hour:02d}:00).",
        )

    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    sent_recent = (
        db.query(Nudge)
        .filter(
            Nudge.case_id == case.id,
            Nudge.status == "SENT",
            Nudge.created_at >= seven_days_ago,
        )
        .count()
    )
    if sent_recent >= config.max_nudges_per_week:
        return (
            False,
            f"Blocked by Frequency Cap ({sent_recent}/{config.max_nudges_per_week} nudges sent in last 7 days).",
        )

    return True, None


def record_blocked_nudge(
    db: Session,
    *,
    case: Case,
    channel: str,
    payment_link: str,
    message_body: str,
    reason: str,
    actor: Optional[User],
) -> Nudge:
    nudge = Nudge(
        case_id=case.id,
        channel=channel,
        payment_link=payment_link,
        message_body=message_body,
        status="BLOCKED",
        blocked_reason=reason,
    )
    db.add(nudge)
    write_audit_log(
        db,
        actor=actor,
        actor_role=actor.role if actor else "SYSTEM",
        action="NUDGE_BLOCKED_COMPLIANCE",
        case_id=case.id,
        old_state={"channel": channel},
        new_state={"status": "BLOCKED", "reason": reason},
    )
    return nudge
