from datetime import date, datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Case, FieldLog, PromiseToPay, User
from app.routers.serializers import serialize_case_summary, serialize_field_log
from app.schemas import (
    CaseSummaryOut,
    CheckInRequest,
    FieldLogOut,
    OfflineSyncBatchRequest,
    PromiseCreateRequest,
    PromiseOut,
)
from app.security import get_current_user, require_roles, write_audit_log
from app.services.scoring import refresh_case_score
from app.services.sentiment import analyze_sentiment

router = APIRouter(prefix="/api/agent", tags=["agent"])


def _process_checkin(db: Session, req: CheckInRequest, actor: User) -> tuple[FieldLog, bool]:
    existing = db.query(FieldLog).filter(FieldLog.client_event_uuid == req.client_event_uuid).first()
    if existing:
        return existing, True

    case = db.query(Case).filter(Case.id == req.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {req.case_id} not found")

    sent_label, sent_score = analyze_sentiment(req.note_text or "")
    log = FieldLog(
        client_event_uuid=req.client_event_uuid,
        case_id=case.id,
        agent_id=actor.id,
        visit_type=req.visit_type,
        gps_lat=req.gps_lat,
        gps_lng=req.gps_lng,
        checked_in_at=req.checked_in_at or datetime.now(timezone.utc),
        note_text=req.note_text,
        note_language=req.note_language,
        sentiment_label=sent_label,
        sentiment_score=sent_score,
        synced_from_offline=req.synced_from_offline,
    )
    db.add(log)

    old_state = {
        "status": case.status,
        "sentiment_label": case.sentiment_label,
        "risk_score": case.risk_score,
    }
    if req.note_text:
        case.sentiment_label = sent_label
        case.sentiment_score = sent_score
    if case.status == "OPEN":
        case.status = "IN_PROGRESS"
    refresh_case_score(db, case)

    write_audit_log(
        db,
        actor=actor,
        actor_role=actor.role,
        action="FIELD_CHECKIN_OFFLINE_SYNCED" if req.synced_from_offline else "FIELD_CHECKIN",
        case_id=case.id,
        old_state=old_state,
        new_state={
            "client_event_uuid": req.client_event_uuid,
            "visit_type": req.visit_type,
            "gps": [req.gps_lat, req.gps_lng],
            "sentiment_label": case.sentiment_label,
            "risk_score": case.risk_score,
        },
    )
    db.flush()
    return log, False


def _process_ptp(db: Session, req: PromiseCreateRequest, actor: User) -> tuple[PromiseToPay, bool]:
    existing = db.query(PromiseToPay).filter(PromiseToPay.client_event_uuid == req.client_event_uuid).first()
    if existing:
        return existing, True

    case = db.query(Case).filter(Case.id == req.case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail=f"Case {req.case_id} not found")

    ptp = PromiseToPay(
        client_event_uuid=req.client_event_uuid,
        case_id=case.id,
        agent_id=actor.id,
        promised_amount=req.promised_amount,
        promised_date=req.promised_date,
        status="PENDING",
    )
    db.add(ptp)

    old_status = case.status
    if case.status not in ("PAID", "CLOSED"):
        case.status = "PTP_LOGGED"
    refresh_case_score(db, case)

    write_audit_log(
        db,
        actor=actor,
        actor_role=actor.role,
        action="PTP_LOGGED",
        case_id=case.id,
        old_state={"status": old_status},
        new_state={
            "client_event_uuid": req.client_event_uuid,
            "promised_amount": req.promised_amount,
            "promised_date": req.promised_date.isoformat(),
            "status": case.status,
        },
    )
    db.flush()
    return ptp, False


@router.get("/worklist", response_model=List[CaseSummaryOut])
def get_agent_worklist(
    agent_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_agent_id = current_user.id if current_user.role == "AGENT" else (agent_id or "usr-agent-1")
    cases = (
        db.query(Case)
        .filter(
            Case.assigned_agent_id == target_agent_id,
            Case.status.notin_(["PAID", "CLOSED"]),
        )
        .order_by(Case.risk_score.desc(), Case.dpd.desc())
        .all()
    )
    return [serialize_case_summary(c, current_user.role) for c in cases]


@router.post("/checkin", response_model=FieldLogOut)
def create_checkin(
    req: CheckInRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    log, _ = _process_checkin(db, req, current_user)
    db.commit()
    db.refresh(log)
    return serialize_field_log(log)


@router.post("/ptp", response_model=PromiseOut)
def create_ptp(
    req: PromiseCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    ptp, _ = _process_ptp(db, req, current_user)
    db.commit()
    db.refresh(ptp)
    return PromiseOut(
        id=ptp.id,
        client_event_uuid=ptp.client_event_uuid,
        case_id=ptp.case_id,
        agent_id=ptp.agent_id,
        promised_amount=ptp.promised_amount,
        promised_date=ptp.promised_date,
        status=ptp.status,
        escalated_to_id=ptp.escalated_to_id,
        escalation_level=ptp.escalation_level,
        created_at=ptp.created_at,
    )


@router.post("/offline-sync")
def sync_offline_batch(
    batch: OfflineSyncBatchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    synced_count = 0
    deduplicated_count = 0
    results = []

    for item in batch.items:
        case_id = item.payload.get("case_id")
        if current_user.role == "AGENT":
            target_case = db.query(Case).filter(Case.id == case_id).first()
            if not target_case or target_case.assigned_agent_id != current_user.id:
                results.append(
                    {
                        "kind": item.kind,
                        "client_event_uuid": item.payload.get("client_event_uuid"),
                        "rejected": True,
                        "reason": "Case not assigned to agent",
                    }
                )
                continue

        if item.kind == "CHECK_IN":
            p = dict(item.payload)
            p["synced_from_offline"] = True
            req = CheckInRequest(**p)
            log, was_dup = _process_checkin(db, req, current_user)
            if was_dup:
                deduplicated_count += 1
            else:
                synced_count += 1
            results.append({"kind": "CHECK_IN", "client_event_uuid": req.client_event_uuid, "deduplicated": was_dup, "id": log.id})
        elif item.kind == "PTP":
            p = dict(item.payload)
            if isinstance(p.get("promised_date"), str):
                p["promised_date"] = date.fromisoformat(p["promised_date"][:10])
            req = PromiseCreateRequest(**p)
            ptp, was_dup = _process_ptp(db, req, current_user)
            if was_dup:
                deduplicated_count += 1
            else:
                synced_count += 1
            results.append({"kind": "PTP", "client_event_uuid": req.client_event_uuid, "deduplicated": was_dup, "id": ptp.id})
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported offline item kind: {item.kind}")

    db.commit()
    return {
        "synced_count": synced_count,
        "deduplicated_count": deduplicated_count,
        "results": results,
    }
