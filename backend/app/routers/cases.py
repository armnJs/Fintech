import csv
import io
from pathlib import Path
from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, Case, User
from app.pipeline.ingest import run_ingestion_pipeline
from app.routers.serializers import serialize_case_detail, serialize_case_summary
from app.schemas import CaseDetailOut, CaseSummaryOut, DisputeRequest, ReassignRequest
from app.security import encrypt_phone, get_current_user, require_roles, write_audit_log
from app.services.allocation import pick_best_agent
from app.services.scoring import get_or_create_config, refresh_case_score, score_case

router = APIRouter(prefix="/api/cases", tags=["cases"])

SAMPLE_CSV_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "sample_overdue_accounts.csv"


def _ingest_csv_text(csv_text: str, db: Session, actor: User) -> dict:
    reader = csv.DictReader(io.StringIO(csv_text))
    config = get_or_create_config(db)

    existing_accounts = {row[0] for row in db.query(Case.account_no).all()}
    seen_in_batch = set()
    created_cases = []
    rejected_duplicates = []
    errors = []

    for row_num, row in enumerate(reader, start=2):
        acc = (row.get("account_no") or "").strip()
        if not acc:
            errors.append({"row": row_num, "reason": "Missing account_no"})
            continue

        if acc in existing_accounts or acc in seen_in_batch:
            reason = (
                f"Duplicate account_no '{acc}' within CSV batch"
                if acc in seen_in_batch
                else f"Account '{acc}' already exists in portfolio"
            )
            rejected_duplicates.append({"row": row_num, "account_no": acc, "reason": reason})
            write_audit_log(
                db,
                actor=actor,
                actor_role=actor.role,
                action="CASE_INTAKE_DUPLICATE_REJECTED",
                case_id=None,
                old_state=None,
                new_state={"account_no": acc, "reason": reason},
            )
            continue

        seen_in_batch.add(acc)
        dpd = int(row.get("dpd") or 0)
        missed_emis = int(row.get("missed_emis") or 1)
        emi_amount = float(row.get("emi_amount") or 1000)
        overdue_amount = float(row.get("overdue_amount") or emi_amount)
        city = (row.get("city") or "Mumbai").strip()
        state = (row.get("state") or "Maharashtra").strip()
        pincode = (row.get("pincode") or "400001").strip()

        scored = score_case(
            dpd=dpd,
            missed_emis=missed_emis,
            overdue_amount=overdue_amount,
            broken_ptps=0,
            sentiment_label="NEUTRAL",
            status="OPEN",
            config=config,
        )

        assigned = None
        if scored["channel"] == "FIELD_AGENT":
            assigned = pick_best_agent(
                db,
                pincode=pincode,
                city=city,
                state=state,
                dpd_bucket=scored["dpd_bucket"],
                risk_score=scored["risk_score"],
            )

        case = Case(
            account_no=acc,
            borrower_name=(row.get("borrower_name") or "Unknown Borrower").strip(),
            phone_encrypted=encrypt_phone(row.get("phone") or "+919800000000"),
            city=city,
            state=state,
            pincode=pincode,
            loan_type=(row.get("loan_type") or "Personal Loan").strip(),
            dpd=dpd,
            dpd_bucket=scored["dpd_bucket"],
            missed_emis=missed_emis,
            emi_amount=emi_amount,
            overdue_amount=overdue_amount,
            risk_score=scored["risk_score"],
            risk_tier=scored["risk_tier"],
            risk_reasons=scored["risk_reasons"],
            next_best_action=scored["next_best_action"],
            is_default=scored["is_default"],
            channel=scored["channel"],
            assigned_agent_id=assigned.id if assigned else None,
            status="OPEN",
            sentiment_label="NEUTRAL",
            sentiment_score=0.0,
        )
        db.add(case)
        db.flush()

        write_audit_log(
            db,
            actor=actor,
            actor_role=actor.role,
            action="CASE_INTAKE_CREATED",
            case_id=case.id,
            old_state=None,
            new_state={
                "account_no": case.account_no,
                "risk_score": case.risk_score,
                "is_default": case.is_default,
                "channel": case.channel,
                "assigned_agent_id": case.assigned_agent_id,
            },
        )
        created_cases.append(serialize_case_summary(case, actor.role))

    db.commit()
    return {
        "created_count": len(created_cases),
        "duplicate_count": len(rejected_duplicates),
        "error_count": len(errors),
        "rejected_duplicates": rejected_duplicates,
        "errors": errors,
        "created_cases": created_cases,
    }


@router.get("", response_model=List[CaseSummaryOut])
def list_cases(
    channel: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    dpd_bucket: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Case)
    if current_user.role == "AGENT":
        q = q.filter(Case.assigned_agent_id == current_user.id)
    if channel:
        q = q.filter(Case.channel == channel)
    if status_filter:
        q = q.filter(Case.status == status_filter)
    if dpd_bucket:
        q = q.filter(Case.dpd_bucket == dpd_bucket)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Case.account_no.ilike(term))
            | (Case.borrower_name.ilike(term))
            | (Case.city.ilike(term))
            | (Case.pincode.ilike(term))
        )
    cases = q.order_by(Case.risk_score.desc(), Case.dpd.desc()).all()
    return [serialize_case_summary(c, current_user.role) for c in cases]


@router.get("/{case_id}", response_model=CaseDetailOut)
def get_case_detail(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    if current_user.role == "AGENT" and case.assigned_agent_id != current_user.id:
        raise HTTPException(status_code=403, detail="Agents can only view their assigned cases")

    audits = (
        db.query(AuditLog)
        .filter(AuditLog.case_id == case.id)
        .order_by(AuditLog.timestamp.desc())
        .all()
    )
    return serialize_case_detail(case, current_user.role, audits)


@router.post("/import")
async def import_cases_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR", "EXEC")),
):
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded")
    cfg = get_or_create_config(db)
    return run_ingestion_pipeline(text, db, cfg, actor=current_user)


@router.post("/intake/csv")
async def upload_cases_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR", "EXEC")),
):
    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded")
    return _ingest_csv_text(text, db, current_user)


@router.post("/intake/sample")
def ingest_sample_csv(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR", "EXEC")),
):
    if not SAMPLE_CSV_PATH.exists():
        raise HTTPException(status_code=404, detail="Sample CSV file not found")
    text = SAMPLE_CSV_PATH.read_text(encoding="utf-8")
    return _ingest_csv_text(text, db, current_user)


@router.post("/{case_id}/reassign", response_model=CaseSummaryOut)
def reassign_case(
    case_id: str,
    req: ReassignRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR")),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    target = db.query(User).filter(User.id == req.agent_id, User.role == "AGENT", User.active.is_(True)).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target active AGENT not found")

    old_agent = case.assigned_agent_id
    case.assigned_agent_id = target.id
    case.channel = "FIELD_AGENT"
    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="CASE_REASSIGNED",
        case_id=case.id,
        old_state={"assigned_agent_id": old_agent},
        new_state={"assigned_agent_id": target.id, "reason": req.reason},
    )
    db.commit()
    db.refresh(case)
    return serialize_case_summary(case, current_user.role)


@router.post("/{case_id}/dispute", response_model=CaseSummaryOut)
def flag_dispute(
    case_id: str,
    req: DisputeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("AGENT", "L1_MGR", "L2_MGR")),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")

    owner = None
    if req.route_to_user_id:
        owner = db.query(User).filter(User.id == req.route_to_user_id).first()
    if not owner:
        owner = db.query(User).filter(User.role == "L1_MGR", User.active.is_(True)).first()

    old_status = case.status
    case.status = "DISPUTED"
    case.dispute_reason = req.reason
    case.dispute_owner_id = owner.id if owner else None
    refresh_case_score(db, case)

    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="DISPUTE_ROUTED",
        case_id=case.id,
        old_state={"status": old_status},
        new_state={
            "status": "DISPUTED",
            "dispute_reason": req.reason,
            "dispute_owner_id": case.dispute_owner_id,
        },
    )
    db.commit()
    db.refresh(case)
    return serialize_case_summary(case, current_user.role)


@router.post("/{case_id}/resolve-dispute", response_model=CaseSummaryOut)
def resolve_dispute(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("L1_MGR", "L2_MGR")),
):
    case = db.query(Case).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Case not found")
    old_status = case.status
    case.status = "IN_PROGRESS"
    refresh_case_score(db, case)
    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="DISPUTE_RESOLVED",
        case_id=case.id,
        old_state={"status": old_status},
        new_state={"status": "IN_PROGRESS"},
    )
    db.commit()
    db.refresh(case)
    return serialize_case_summary(case, current_user.role)
