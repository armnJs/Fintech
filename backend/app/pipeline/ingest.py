import csv
import io
import re
from typing import Any, Iterable, Optional, Union

from sqlalchemy.orm import Session

from app.models import Case, SystemConfig, User
from app.security import encrypt_phone, write_audit_log
from app.services.scoring import compute_dpd_bucket, score_case

PINCODE_GEO: dict[str, tuple[str, str]] = {
    "400001": ("Mumbai", "Maharashtra"),
    "400051": ("Mumbai", "Maharashtra"),
    "411001": ("Pune", "Maharashtra"),
    "110001": ("New Delhi", "Delhi"),
    "560001": ("Bengaluru", "Karnataka"),
    "600001": ("Chennai", "Tamil Nadu"),
    "500001": ("Hyderabad", "Telangana"),
    "700001": ("Kolkata", "West Bengal"),
    "380001": ("Ahmedabad", "Gujarat"),
    "302001": ("Jaipur", "Rajasthan"),
    "226001": ("Lucknow", "Uttar Pradesh"),
}

PINCODE_PREFIX_GEO: dict[str, tuple[str, str]] = {
    "400": ("Mumbai", "Maharashtra"),
    "411": ("Pune", "Maharashtra"),
    "110": ("New Delhi", "Delhi"),
    "560": ("Bengaluru", "Karnataka"),
    "600": ("Chennai", "Tamil Nadu"),
    "500": ("Hyderabad", "Telangana"),
    "700": ("Kolkata", "West Bengal"),
    "380": ("Ahmedabad", "Gujarat"),
    "302": ("Jaipur", "Rajasthan"),
    "226": ("Lucknow", "Uttar Pradesh"),
}


def normalize_phone(raw_phone: str) -> str:
    """Normalize Indian phone numbers to +91XXXXXXXXXX format."""
    if not raw_phone or not str(raw_phone).strip():
        raise ValueError("Missing phone number")
    digits = re.sub(r"\D", "", str(raw_phone))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) != 10:
        raise ValueError(f"Invalid phone number: {raw_phone}")
    return f"+91{digits}"


def enrich_geo(
    pincode: str,
    city: Optional[str] = None,
    state: Optional[str] = None,
) -> tuple[str, str]:
    """Resolve city and state from pincode_geo lookup, with prefix and input fallbacks."""
    clean_pin = str(pincode or "").strip()
    if clean_pin in PINCODE_GEO:
        return PINCODE_GEO[clean_pin]
    prefix = clean_pin[:3]
    if prefix in PINCODE_PREFIX_GEO:
        return PINCODE_PREFIX_GEO[prefix]
    return (
        (city or "Unknown").strip() or "Unknown",
        (state or "Unknown").strip() or "Unknown",
    )


def _iter_rows(rows: Union[str, Iterable[dict[str, Any]]]) -> Iterable[dict[str, Any]]:
    if isinstance(rows, str):
        reader = csv.DictReader(io.StringIO(rows))
        return list(reader)
    return rows


def run_ingestion_pipeline(
    rows: Union[str, Iterable[dict[str, Any]]],
    db: Session,
    config: SystemConfig,
    actor: Optional[User] = None,
) -> dict[str, Any]:
    """Ingest CSV or dict rows: validate, normalize phone, enrich geo, deduplicate, and score."""
    created = 0
    duplicates = 0
    invalid = 0
    errors: list[dict[str, Any]] = []

    existing_accounts = {
        acc for (acc,) in db.query(Case.account_no).all()
    }
    seen_in_batch: set[str] = set()

    for idx, raw in enumerate(_iter_rows(rows), start=1):
        try:
            account_no = str(raw.get("account_no") or "").strip()
            borrower_name = str(raw.get("borrower_name") or "").strip()
            pincode = str(raw.get("pincode") or "").strip()
            if not account_no or not borrower_name or not pincode:
                raise ValueError("account_no, borrower_name, and pincode are required")

            if account_no in existing_accounts or account_no in seen_in_batch:
                duplicates += 1
                continue

            normalized_phone = normalize_phone(str(raw.get("phone") or raw.get("phone_number") or ""))
            dpd = int(raw.get("dpd", 0))
            missed_emis = int(raw.get("missed_emis", 1))
            emi_amount = float(raw.get("emi_amount", 0.0))
            overdue_amount = float(raw.get("overdue_amount", 0.0))
            if dpd < 0 or emi_amount <= 0 or overdue_amount < 0:
                raise ValueError("dpd/overdue_amount must be non-negative and emi_amount > 0")

            city, state = enrich_geo(pincode, raw.get("city"), raw.get("state"))
            sentiment_label = str(raw.get("sentiment_label") or "NEUTRAL").upper()
            status = str(raw.get("status") or "OPEN").upper()

            scored = score_case(
                dpd=dpd,
                missed_emis=missed_emis,
                overdue_amount=overdue_amount,
                broken_ptps=int(raw.get("broken_ptps", 0)),
                sentiment_label=sentiment_label,
                status=status,
                config=config,
            )

            case = Case(
                portfolio_id=str(raw.get("portfolio_id") or "NBFC_RETAIL_IN"),
                account_no=account_no,
                borrower_name=borrower_name,
                phone_encrypted=encrypt_phone(normalized_phone),
                city=city,
                state=state,
                pincode=pincode,
                loan_type=str(raw.get("loan_type") or "Personal Loan"),
                dpd=dpd,
                dpd_bucket=compute_dpd_bucket(dpd),
                missed_emis=missed_emis,
                emi_amount=emi_amount,
                overdue_amount=overdue_amount,
                risk_score=scored["risk_score"],
                risk_tier=scored["risk_tier"],
                risk_reasons=scored["risk_reasons"],
                next_best_action=scored["next_best_action"],
                is_default=scored["is_default"],
                channel=scored["channel"],
                status=status,
                sentiment_label=sentiment_label,
            )
            db.add(case)
            seen_in_batch.add(account_no)
            created += 1
        except (ValueError, TypeError) as exc:
            invalid += 1
            errors.append({"row": idx, "error": str(exc)})

    if created > 0:
        db.flush()
        if actor is not None:
            write_audit_log(
                db=db,
                actor=actor,
                action="PIPELINE_INGEST",
                entity_type="case",
                entity_id="BATCH",
                details={"created": created, "duplicates": duplicates, "invalid": invalid},
            )
        db.commit()

    return {
        "created": created,
        "duplicates": duplicates,
        "invalid": invalid,
        "errors": errors,
    }
