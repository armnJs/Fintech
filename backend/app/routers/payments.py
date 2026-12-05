from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Case, Payment, PromiseToPay, User
from app.schemas import PaymentInitiateRequest, PaymentOut, PaymentWebhookRequest
from app.security import get_current_user, require_roles, write_audit_log
from app.services.scoring import apply_learning_outcome, refresh_case_score

router = APIRouter(prefix="/api/payments", tags=["payments"])


@router.get("", response_model=List[PaymentOut])
def list_payments(
    case_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Payment)
    if case_id:
        q = q.filter(Payment.case_id == case_id)
    rows = q.order_by(Payment.created_at.desc()).all()
    return [
        PaymentOut(
            id=p.id,
            case_id=p.case_id,
            gateway_txn_id=p.gateway_txn_id,
            amount=p.amount,
            method=p.method,
            status=p.status,
            receipt_no=p.receipt_no,
            confirmed_at=p.confirmed_at,
            created_at=p.created_at,
        )
        for p in rows
    ]


@router.post("/initiate", response_model=PaymentOut)
def initiate_payment(
    req: PaymentInitiateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    case = db.query(Case).filter(Case.id == req.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if case.status in ("PAID", "CLOSED"):
        raise HTTPException(status_code=400, detail="Case is already PAID/CLOSED")

    method = req.method.upper()
    if method not in ("UPI", "CASH_FIELD", "PAYMENT_LINK", "CARD"):
        raise HTTPException(status_code=400, detail="Unsupported payment method")

    txn_id = f"TXN-RIQ-{uuid.uuid4().hex[:10].upper()}"
    payment = Payment(
        case_id=case.id,
        gateway_txn_id=txn_id,
        amount=req.amount,
        method=method,
        status="INITIATED",
    )
    db.add(payment)

    # IMPORTANT: Case is NOT marked PAID until gateway webhook confirmation!
    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="PAYMENT_INITIATED",
        case_id=case.id,
        old_state={"case_status": case.status},
        new_state={"gateway_txn_id": txn_id, "amount": req.amount, "method": method, "payment_status": "INITIATED"},
    )
    db.commit()
    db.refresh(payment)
    return PaymentOut(
        id=payment.id,
        case_id=payment.case_id,
        gateway_txn_id=payment.gateway_txn_id,
        amount=payment.amount,
        method=payment.method,
        status=payment.status,
        receipt_no=payment.receipt_no,
        confirmed_at=payment.confirmed_at,
        created_at=payment.created_at,
    )


@router.post("/webhook")
def payment_gateway_webhook(req: PaymentWebhookRequest, db: Session = Depends(get_db)):
    """Idempotent payment gateway callback: only moves a case to PAID once upon CONFIRMED."""
    payment = db.query(Payment).filter(Payment.gateway_txn_id == req.gateway_txn_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Unknown gateway_txn_id")

    case = db.query(Case).filter(Case.id == payment.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Associated case not found")

    if payment.status == "CONFIRMED":
        write_audit_log(
            db,
            actor=None,
            actor_role="GATEWAY_WEBHOOK",
            action="PAYMENT_DUPLICATE_WEBHOOK_REJECTED",
            case_id=case.id,
            old_state={"gateway_txn_id": payment.gateway_txn_id, "status": "CONFIRMED"},
            new_state={"rejected": True},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate webhook rejected: {payment.gateway_txn_id} already CONFIRMED (Receipt {payment.receipt_no}).",
        )

    incoming = req.status.upper()
    if incoming == "FAILED":
        payment.status = "FAILED"
        write_audit_log(
            db,
            actor=None,
            actor_role="GATEWAY_WEBHOOK",
            action="PAYMENT_FAILED",
            case_id=case.id,
            old_state={"status": "INITIATED"},
            new_state={"gateway_txn_id": payment.gateway_txn_id, "status": "FAILED"},
        )
        db.commit()
        return {"accepted": True, "status": "FAILED", "case_status": case.status}

    now = datetime.now(timezone.utc)
    receipt_no = f"RCPT-RIQ-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:5].upper()}"
    old_case_status = case.status

    payment.status = "CONFIRMED"
    payment.receipt_no = receipt_no
    payment.confirmed_at = now

    case.overdue_amount = max(0.0, round(case.overdue_amount - payment.amount, 2))
    if case.overdue_amount <= 0:
        case.status = "PAID"
    refresh_case_score(db, case)

    # Fulfill any pending PTPs on this case
    pending_ptps = (
        db.query(PromiseToPay)
        .filter(PromiseToPay.case_id == case.id, PromiseToPay.status == "PENDING")
        .all()
    )
    for ptp in pending_ptps:
        ptp.status = "KEPT"

    write_audit_log(
        db,
        actor=None,
        actor_role="GATEWAY_WEBHOOK",
        action="PAYMENT_CONFIRMED",
        case_id=case.id,
        old_state={"case_status": old_case_status, "payment_status": "INITIATED"},
        new_state={
            "case_status": case.status,
            "payment_status": "CONFIRMED",
            "gateway_txn_id": payment.gateway_txn_id,
            "receipt_no": receipt_no,
            "amount": payment.amount,
        },
    )

    learning_event = apply_learning_outcome(db, case=case, outcome_type="PAYMENT_CONFIRMED")
    db.commit()

    return {
        "accepted": True,
        "payment_id": payment.id,
        "gateway_txn_id": payment.gateway_txn_id,
        "status": "CONFIRMED",
        "receipt_no": receipt_no,
        "confirmed_at": now.isoformat(),
        "case_id": case.id,
        "account_no": case.account_no,
        "case_status": case.status,
        "learning_summary": learning_event.delta_summary,
    }


@router.get("/{payment_id}/receipt")
def get_digital_receipt(
    payment_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != "CONFIRMED":
        raise HTTPException(status_code=400, detail="Receipt is only issued after gateway confirmation")
    case = db.query(Case).filter(Case.id == payment.case_id).first()
    return {
        "receipt_no": payment.receipt_no,
        "gateway_txn_id": payment.gateway_txn_id,
        "account_no": case.account_no if case else None,
        "borrower_name": case.borrower_name if case else None,
        "amount_paid": payment.amount,
        "method": payment.method,
        "confirmed_at": payment.confirmed_at,
        "issuer": "Recover-IQ Auditable Collections Platform",
    }


@router.post("/simulate-next-day")
def simulate_next_day_ptp_sweep(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR", "EXEC")),
):
    """Evaluate pending PTPs as of tomorrow (today + 1 day), flagging broken promises & auto-escalating."""
    eval_cutoff = date.today() + timedelta(days=1)
    l1_mgr = db.query(User).filter(User.role == "L1_MGR", User.active.is_(True)).first()
    l2_mgr = db.query(User).filter(User.role == "L2_MGR", User.active.is_(True)).first()

    overdue_ptps = (
        db.query(PromiseToPay)
        .filter(PromiseToPay.status == "PENDING", PromiseToPay.promised_date <= eval_cutoff)
        .all()
    )

    escalated = []
    for ptp in overdue_ptps:
        case = db.query(Case).filter(Case.id == ptp.case_id).first()
        if not case or case.status in ("PAID", "CLOSED"):
            continue

        old_status = case.status
        ptp.status = "BROKEN"
        ptp.escalation_level = 1 if ptp.escalation_level == 0 else 2
        escalate_target = l2_mgr if ptp.escalation_level >= 2 and l2_mgr else l1_mgr
        ptp.escalated_to_id = escalate_target.id if escalate_target else None

        case.status = "ESCALATED"
        case.dpd += 1
        refresh_case_score(db, case)

        write_audit_log(
            db,
            actor=current_user,
            actor_role=current_user.role,
            action="PTP_BROKEN_AUTO_ESCALATED",
            case_id=case.id,
            old_state={"case_status": old_status, "ptp_status": "PENDING"},
            new_state={
                "case_status": "ESCALATED",
                "ptp_status": "BROKEN",
                "escalation_level": ptp.escalation_level,
                "escalated_to": escalate_target.name if escalate_target else None,
                "new_risk_score": case.risk_score,
            },
        )
        learning_ev = apply_learning_outcome(db, case=case, outcome_type="PTP_BROKEN")
        escalated.append({
            "ptp_id": ptp.id,
            "case_id": case.id,
            "account_no": case.account_no,
            "borrower_name": case.borrower_name,
            "promised_amount": ptp.promised_amount,
            "promised_date": ptp.promised_date.isoformat(),
            "escalated_to": escalate_target.name if escalate_target else "L1 Manager",
            "new_risk_score": case.risk_score,
            "learning_summary": learning_ev.delta_summary,
        })

    db.commit()
    return {
        "evaluated_through": eval_cutoff.isoformat(),
        "broken_ptp_count": len(escalated),
        "escalations": escalated,
    }
