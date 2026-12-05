from datetime import datetime, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Case, Nudge, Payment, User
from app.schemas import NudgeOut, NudgeSendRequest
from app.security import get_current_user, require_roles, write_audit_log
from app.services.compliance import check_nudge_compliance, record_blocked_nudge
from app.services.scoring import get_or_create_config

router = APIRouter(prefix="/api/nudges", tags=["nudges"])


@router.get("", response_model=List[NudgeOut])
def list_nudges(
    case_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Nudge)
    if case_id:
        q = q.filter(Nudge.case_id == case_id)
    nudges = q.order_by(Nudge.created_at.desc()).limit(100).all()
    return [
        NudgeOut(
            id=n.id,
            case_id=n.case_id,
            channel=n.channel,
            payment_link=n.payment_link,
            message_body=n.message_body,
            status=n.status,
            sent_at=n.sent_at,
            blocked_reason=n.blocked_reason,
            created_at=n.created_at,
        )
        for n in nudges
    ]


@router.post("/send", response_model=NudgeOut)
def send_nudge(
    req: NudgeSendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    case = db.query(Case).filter(Case.id == req.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    channel = req.channel.upper()
    if channel not in ("SMS", "WHATSAPP", "EMAIL"):
        raise HTTPException(status_code=400, detail="Channel must be SMS, WHATSAPP, or EMAIL")

    # Ensure there is an INITIATED payment link reference for digital self-cure tracking
    pending_pay = (
        db.query(Payment)
        .filter(Payment.case_id == case.id, Payment.status == "INITIATED")
        .first()
    )
    if not pending_pay:
        txn_id = f"TXN-RIQ-{uuid.uuid4().hex[:8].upper()}"
        pending_pay = Payment(
            case_id=case.id,
            gateway_txn_id=txn_id,
            amount=case.emi_amount,
            method="PAYMENT_LINK",
            status="INITIATED",
        )
        db.add(pending_pay)
        db.flush()

    pay_link = f"https://pay.recoveriq.demo/{pending_pay.gateway_txn_id}"
    body = req.custom_message or (
        f"Dear {case.borrower_name}, your {case.loan_type} ({case.account_no}) has Rs.{case.overdue_amount:,.0f} "
        f"overdue ({case.dpd} DPD). Pay securely at {pay_link}."
    )

    config = get_or_create_config(db)
    allowed, reason = check_nudge_compliance(db, case, config)

    if not allowed:
        nudge = record_blocked_nudge(
            db,
            case=case,
            channel=channel,
            payment_link=pay_link,
            message_body=body,
            reason=reason or "Blocked by compliance rule",
            actor=current_user,
        )
        db.commit()
        db.refresh(nudge)
        return NudgeOut(
            id=nudge.id,
            case_id=nudge.case_id,
            channel=nudge.channel,
            payment_link=nudge.payment_link,
            message_body=nudge.message_body,
            status=nudge.status,
            sent_at=nudge.sent_at,
            blocked_reason=nudge.blocked_reason,
            created_at=nudge.created_at,
        )

    now = datetime.now(timezone.utc)
    nudge = Nudge(
        case_id=case.id,
        channel=channel,
        payment_link=pay_link,
        message_body=body,
        status="SENT",
        sent_at=now,
    )
    db.add(nudge)
    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="NUDGE_SENT",
        case_id=case.id,
        old_state=None,
        new_state={"channel": channel, "payment_link": pay_link, "gateway_txn_id": pending_pay.gateway_txn_id},
    )
    db.commit()
    db.refresh(nudge)
    return NudgeOut(
        id=nudge.id,
        case_id=nudge.case_id,
        channel=nudge.channel,
        payment_link=nudge.payment_link,
        message_body=nudge.message_body,
        status=nudge.status,
        sent_at=nudge.sent_at,
        blocked_reason=nudge.blocked_reason,
        created_at=nudge.created_at,
    )
