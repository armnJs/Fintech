from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Case, FieldLog, Nudge, Payment
from app.pipeline import (
    compute_portfolio_rollups,
    run_ingestion_pipeline,
    run_scoring_and_routing_pipeline,
)
from app.security import decrypt_phone
from app.services.scoring import get_or_create_config


def _make_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_run_ingestion_pipeline_valid_duplicate_invalid():
    db = _make_db()
    config = get_or_create_config(db)

    rows = [
        {
            "account_no": "ACC-1001",
            "borrower_name": "Aarav Sharma",
            "phone": "98765 43210",
            "pincode": "400001",
            "dpd": 45,
            "missed_emis": 2,
            "emi_amount": 12000.0,
            "overdue_amount": 24000.0,
            "sentiment_label": "NEGATIVE",
        },
        {
            # Duplicate in same batch
            "account_no": "ACC-1001",
            "borrower_name": "Aarav Sharma",
            "phone": "9876543210",
            "pincode": "400001",
            "dpd": 45,
            "missed_emis": 2,
            "emi_amount": 12000.0,
            "overdue_amount": 24000.0,
        },
        {
            # Invalid phone
            "account_no": "ACC-1002",
            "borrower_name": "Priya Nair",
            "phone": "12345",
            "pincode": "560001",
            "dpd": 15,
            "missed_emis": 1,
            "emi_amount": 5000.0,
            "overdue_amount": 5000.0,
        },
    ]

    result = run_ingestion_pipeline(rows, db, config)
    assert result["created"] == 1
    assert result["duplicates"] == 1
    assert result["invalid"] == 1
    assert len(result["errors"]) == 1

    saved = db.query(Case).filter(Case.account_no == "ACC-1001").first()
    assert saved is not None
    assert saved.city == "Mumbai"
    assert saved.state == "Maharashtra"
    assert decrypt_phone(saved.phone_encrypted) == "+919876543210"

    # Re-ingesting same account_no should count as DB duplicate
    result2 = run_ingestion_pipeline([rows[0]], db, config)
    assert result2["created"] == 0
    assert result2["duplicates"] == 1


def test_run_scoring_and_routing_pipeline():
    db = _make_db()
    config = get_or_create_config(db)

    field_case = Case(
        account_no="ACC-2001",
        borrower_name="Vikram Rao",
        phone_encrypted="enc",
        city="Pune",
        state="Maharashtra",
        pincode="411001",
        dpd=75,
        dpd_bucket="61-90",
        missed_emis=4,
        emi_amount=10000.0,
        overdue_amount=40000.0,
        channel="DIGITAL_SELF_CURE",
        sentiment_label="NEGATIVE",
    )
    digital_case = Case(
        account_no="ACC-2002",
        borrower_name="Neha Gupta",
        phone_encrypted="enc",
        city="New Delhi",
        state="Delhi",
        pincode="110001",
        dpd=10,
        dpd_bucket="1-30",
        missed_emis=1,
        emi_amount=4000.0,
        overdue_amount=4000.0,
        channel="DIGITAL_SELF_CURE",
        sentiment_label="POSITIVE",
    )

    scored = run_scoring_and_routing_pipeline([field_case, digital_case], config)
    assert len(scored) == 2

    assert scored[0]["account_no"] == "ACC-2001"
    assert scored[0]["is_default"] is True
    assert scored[0]["channel"] == "FIELD"
    assert scored[0]["risk_score"] >= 50.0
    assert len(scored[0]["risk_reasons"]) > 0

    assert scored[1]["account_no"] == "ACC-2002"
    assert scored[1]["is_default"] is False
    assert scored[1]["channel"] == "DIGITAL"


def test_compute_portfolio_rollups():
    db = _make_db()
    c1 = Case(
        account_no="ACC-3001",
        borrower_name="Rohan Mehta",
        phone_encrypted="enc",
        city="Mumbai",
        state="Maharashtra",
        pincode="400001",
        dpd=20,
        dpd_bucket="1-30",
        missed_emis=1,
        emi_amount=5000.0,
        overdue_amount=5000.0,
        channel="DIGITAL_SELF_CURE",
        status="PAID",
        sentiment_label="POSITIVE",
    )
    c2 = Case(
        account_no="ACC-3002",
        borrower_name="Sneha Iyer",
        phone_encrypted="enc",
        city="Bengaluru",
        state="Karnataka",
        pincode="560001",
        dpd=95,
        dpd_bucket="90+",
        missed_emis=4,
        emi_amount=10000.0,
        overdue_amount=15000.0,
        channel="FIELD_AGENT",
        status="OPEN",
        sentiment_label="NEGATIVE",
    )
    db.add_all([c1, c2])
    db.flush()

    db.add(Payment(case_id=c1.id, amount=5000.0, method="UPI", gateway_txn_id="TXN-1", status="CONFIRMED"))
    db.add(FieldLog(client_event_uuid="evt-1", case_id=c2.id, agent_id="agent-1", visit_type="FIELD_VISIT", note_text="Met borrower"))
    db.add(Nudge(case_id=c1.id, channel="WHATSAPP", payment_link="https://pay.test/1", message_body="Pay now", status="SENT"))
    db.commit()

    rollups = compute_portfolio_rollups(db)
    assert rollups["total_cases"] == 2
    assert rollups["recovered_cases"] == 1
    assert rollups["total_overdue"] == 20000.0
    assert rollups["total_collected"] == 5000.0
    assert rollups["collection_rate"] == 0.2
    assert rollups["ageing_buckets"]["1-30"]["count"] == 1
    assert rollups["ageing_buckets"]["90+"]["count"] == 1
    assert rollups["cost_per_recovery"] == 255.0
    assert len(rollups["sentiment_rollups"]) == 2
