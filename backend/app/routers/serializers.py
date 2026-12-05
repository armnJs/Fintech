from app.models import AuditLog, Case, FieldLog, Nudge, Payment, PromiseToPay
from app.schemas import (
    AuditLogOut,
    CaseDetailOut,
    CaseSummaryOut,
    FieldLogOut,
    NudgeOut,
    PaymentOut,
    PromiseOut,
)
from app.security import mask_phone_for_role


def serialize_case_summary(case: Case, viewer_role: str) -> CaseSummaryOut:
    return CaseSummaryOut(
        id=case.id,
        portfolio_id=case.portfolio_id,
        account_no=case.account_no,
        borrower_name=case.borrower_name,
        phone_masked=mask_phone_for_role(case.phone_encrypted, viewer_role),
        city=case.city,
        state=case.state,
        pincode=case.pincode,
        loan_type=case.loan_type,
        dpd=case.dpd,
        dpd_bucket=case.dpd_bucket,
        missed_emis=case.missed_emis,
        emi_amount=case.emi_amount,
        overdue_amount=case.overdue_amount,
        risk_score=case.risk_score,
        risk_tier=case.risk_tier,
        risk_reasons=case.risk_reasons or [],
        next_best_action=case.next_best_action,
        is_default=case.is_default,
        channel=case.channel,
        assigned_agent_id=case.assigned_agent_id,
        assigned_agent_name=case.assigned_agent.name if case.assigned_agent else None,
        status=case.status,
        dispute_reason=case.dispute_reason,
        dispute_owner_id=case.dispute_owner_id,
        sentiment_label=case.sentiment_label,
        sentiment_score=case.sentiment_score,
        updated_at=case.updated_at,
    )


def serialize_field_log(log: FieldLog) -> FieldLogOut:
    return FieldLogOut(
        id=log.id,
        client_event_uuid=log.client_event_uuid,
        case_id=log.case_id,
        agent_id=log.agent_id,
        agent_name=log.agent.name if log.agent else None,
        visit_type=log.visit_type,
        gps_lat=log.gps_lat,
        gps_lng=log.gps_lng,
        checked_in_at=log.checked_in_at,
        note_text=log.note_text,
        note_language=log.note_language,
        sentiment_label=log.sentiment_label,
        sentiment_score=log.sentiment_score,
        synced_from_offline=log.synced_from_offline,
    )


def serialize_case_detail(case: Case, viewer_role: str, audit_logs: list[AuditLog]) -> CaseDetailOut:
    summary = serialize_case_summary(case, viewer_role)
    return CaseDetailOut(
        **summary.model_dump(),
        field_logs=[
            serialize_field_log(l)
            for l in sorted(case.field_logs, key=lambda x: x.checked_in_at, reverse=True)
        ],
        promises=[
            PromiseOut(
                id=p.id,
                client_event_uuid=p.client_event_uuid,
                case_id=p.case_id,
                agent_id=p.agent_id,
                promised_amount=p.promised_amount,
                promised_date=p.promised_date,
                status=p.status,
                escalated_to_id=p.escalated_to_id,
                escalation_level=p.escalation_level,
                created_at=p.created_at,
            )
            for p in sorted(case.promises, key=lambda x: x.created_at, reverse=True)
        ],
        payments=[
            PaymentOut(
                id=pay.id,
                case_id=pay.case_id,
                gateway_txn_id=pay.gateway_txn_id,
                amount=pay.amount,
                method=pay.method,
                status=pay.status,
                receipt_no=pay.receipt_no,
                confirmed_at=pay.confirmed_at,
                created_at=pay.created_at,
            )
            for pay in sorted(case.payments, key=lambda x: x.created_at, reverse=True)
        ],
        nudges=[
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
            for n in sorted(case.nudges, key=lambda x: x.created_at, reverse=True)
        ],
        audit_logs=[
            AuditLogOut(
                id=a.id,
                case_id=a.case_id,
                actor_id=a.actor_id,
                actor_role=a.actor_role,
                action=a.action,
                old_state=a.old_state,
                new_state=a.new_state,
                timestamp=a.timestamp,
            )
            for a in audit_logs
        ],
    )
