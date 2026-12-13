import os
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.models import AuditLog, Case, User
from app.schemas import SystemConfigUpdate
from app.security import compute_audit_row_hash, get_current_user, require_roles, write_audit_log
from app.services.compliance import get_effective_hour, is_within_quiet_hours
from app.services.scoring import get_or_create_config, refresh_case_score
from app.services.seed import seed_database

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/config")
def get_config(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cfg = get_or_create_config(db)
    effective_hour = get_effective_hour(cfg)
    return {
        "default_emi_threshold": cfg.default_emi_threshold,
        "quiet_start_hour": cfg.quiet_start_hour,
        "quiet_end_hour": cfg.quiet_end_hour,
        "max_nudges_per_week": cfg.max_nudges_per_week,
        "risk_weights": cfg.risk_weights,
        "data_retention_days": cfg.data_retention_days,
        "simulated_hour_override": cfg.simulated_hour_override,
        "effective_hour_ist": effective_hour,
        "currently_in_quiet_hours": is_within_quiet_hours(
            effective_hour, cfg.quiet_start_hour, cfg.quiet_end_hour
        ),
    }


@router.patch("/config")
def update_config(
    req: SystemConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXEC")),
):
    cfg = get_or_create_config(db)
    old = {
        "default_emi_threshold": cfg.default_emi_threshold,
        "quiet_start_hour": cfg.quiet_start_hour,
        "quiet_end_hour": cfg.quiet_end_hour,
        "max_nudges_per_week": cfg.max_nudges_per_week,
        "simulated_hour_override": cfg.simulated_hour_override,
    }

    recompute = False
    if req.default_emi_threshold is not None:
        cfg.default_emi_threshold = req.default_emi_threshold
        recompute = True
    if req.quiet_start_hour is not None:
        cfg.quiet_start_hour = req.quiet_start_hour
    if req.quiet_end_hour is not None:
        cfg.quiet_end_hour = req.quiet_end_hour
    if req.max_nudges_per_week is not None:
        cfg.max_nudges_per_week = req.max_nudges_per_week
    if req.data_retention_days is not None:
        cfg.data_retention_days = req.data_retention_days
    if req.simulated_hour_override is not None:
        cfg.simulated_hour_override = None if req.simulated_hour_override == -1 else req.simulated_hour_override

    if recompute:
        for case in db.query(Case).filter(Case.status.notin_(["PAID", "CLOSED"])).all():
            refresh_case_score(db, case, cfg)

    write_audit_log(
        db,
        actor=current_user,
        actor_role=current_user.role,
        action="SYSTEM_CONFIG_UPDATED",
        case_id=None,
        old_state=old,
        new_state={
            "default_emi_threshold": cfg.default_emi_threshold,
            "quiet_start_hour": cfg.quiet_start_hour,
            "quiet_end_hour": cfg.quiet_end_hour,
            "max_nudges_per_week": cfg.max_nudges_per_week,
            "simulated_hour_override": cfg.simulated_hour_override,
        },
    )
    db.commit()
    return get_config(db=db, current_user=current_user)


@router.post("/demo-reset")
def demo_reset(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXEC")),
):
    if os.getenv("ENV") == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="demo-reset is disabled in production",
        )
    bind = db.get_bind()
    db.close()
    Base.metadata.drop_all(bind=bind)
    Base.metadata.create_all(bind=bind)
    seed_database(db)
    return {"status": "reset_complete"}


@router.get("/audit/verify-chain")
def verify_audit_chain(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("EXEC")),
):
    entries = (
        db.query(AuditLog)
        .order_by(AuditLog.timestamp.asc(), AuditLog.id.asc())
        .all()
    )
    expected_prev = "GENESIS"
    for idx, entry in enumerate(entries):
        if entry.prev_hash != expected_prev:
            return {
                "valid": False,
                "checked_count": idx + 1,
                "broken_at_id": entry.id,
                "reason": "prev_hash_mismatch",
            }
        recomputed = compute_audit_row_hash(
            prev_hash=entry.prev_hash,
            case_id=entry.case_id,
            actor_id=entry.actor_id,
            actor_role=entry.actor_role,
            action=entry.action,
            old_state=entry.old_state,
            new_state=entry.new_state,
        )
        if entry.row_hash != recomputed:
            return {
                "valid": False,
                "checked_count": idx + 1,
                "broken_at_id": entry.id,
                "reason": "row_hash_mismatch",
            }
        expected_prev = entry.row_hash
    return {
        "valid": True,
        "checked_count": len(entries),
        "head_hash": expected_prev if entries else None,
    }


@router.get("/audit-logs")
def list_audit_logs(
    case_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(AuditLog)
    if case_id:
        q = q.filter(AuditLog.case_id == case_id)
    if action:
        q = q.filter(AuditLog.action == action)
    if current_user.role == "AGENT":
        assigned_ids = [
            c.id for c in db.query(Case.id).filter(Case.assigned_agent_id == current_user.id).all()
        ]
        q = q.filter(AuditLog.case_id.in_(assigned_ids) if assigned_ids else False)

    rows = q.order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": r.id,
            "case_id": r.case_id,
            "actor_id": r.actor_id,
            "actor_role": r.actor_role,
            "action": r.action,
            "old_state": r.old_state,
            "new_state": r.new_state,
            "timestamp": r.timestamp,
        }
        for r in rows
    ]


@router.get("/scalability")
def get_scalability_blueprint():
    return {
        "stages": [
            {
                "stage": "Phase 1: Single-Branch Pilot (Current Prototype)",
                "target_scale": "1,000 – 10,000 overdue accounts, 1 NBFC portfolio",
                "architecture": "Unified Next.js PWA + FastAPI API + Single relational DB (SQLite/PostgreSQL) with Fernet PII encryption & RBAC.",
            },
            {
                "stage": "Phase 2: Regional Multi-City Rollout",
                "target_scale": "50,000 – 250,000 accounts, 500+ field agents",
                "architecture": "Managed PostgreSQL with Row-Level Security (RLS) + Read Replicas for Executive/Manager analytics + Redis cache for worklists.",
            },
            {
                "stage": "Phase 3: Multi-Region, Multi-Portfolio Enterprise",
                "target_scale": "5M+ accounts across multiple banks/NBFC tenants",
                "architecture": "Kafka/Amazon SQS event bus for CSV/LMS intake, async digital nudges, and webhook ingestion; PostgreSQL declarative partitioning by portfolio_id & state; S3/Glacier 7-year audit log archival.",
            },
        ]
    }
