from datetime import date, timedelta
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import SystemConfig, User
from app.services.scoring import score_case
from app.services.seed import seed_database


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_syn_02_to_04_mixed_batch_and_foreign_case_rejected(client: TestClient):
    all_cases = client.get("/api/cases", headers={"X-User-Role": "L1_MGR"}).json()
    agent1_cases = client.get("/api/cases", headers={"X-User-Id": "usr-agent-1"}).json()
    agent1_ids = {c["id"] for c in agent1_cases}
    foreign_case = next(c for c in all_cases if c["id"] not in agent1_ids)

    batch = {
        "items": [
            {
                "kind": "CHECK_IN",
                "payload": {
                    "client_event_uuid": str(uuid.uuid4()),
                    "case_id": agent1_cases[0]["id"],
                    "visit_type": "FIELD_VISIT",
                    "note_text": "Valid check-in",
                },
            },
            {
                "kind": "CHECK_IN",
                "payload": {
                    "client_event_uuid": str(uuid.uuid4()),
                    "case_id": foreign_case["id"],
                    "visit_type": "FIELD_VISIT",
                    "note_text": "Foreign case",
                },
            },
        ]
    }
    res = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    assert res.status_code == 200
    assert res.json()["synced_count"] == 1


def test_ptp_04_negative_or_zero_amount_rejected(client: TestClient):
    future = (date.today() + timedelta(days=3)).isoformat()
    for bad_amt in (0, -500):
        res = client.post(
            "/api/agent/ptp",
            json={
                "client_event_uuid": str(uuid.uuid4()),
                "case_id": "case-001",
                "promised_amount": bad_amt,
                "promised_date": future,
            },
            headers={"X-User-Id": "usr-agent-1"},
        )
        assert res.status_code == 422


def test_not_04_sqli_xss_payload_stored_safely(client: TestClient):
    payload = "'; DROP TABLE cases; -- <script>alert(1)</script>"
    res = client.post(
        "/api/agent/checkin",
        json={
            "client_event_uuid": str(uuid.uuid4()),
            "case_id": "case-001",
            "visit_type": "FIELD_VISIT",
            "note_text": payload,
        },
        headers={"X-User-Id": "usr-agent-1"},
    )
    assert res.status_code == 200
    assert res.json()["note_text"] == payload


def test_scr_02_05_rte_04_scoring_clamps_and_channel_boundary():
    cfg = SystemConfig(default_emi_threshold=2)
    res = score_case(
        dpd=200,
        missed_emis=10,
        overdue_amount=500000,
        broken_ptps=5,
        sentiment_label="NEGATIVE",
        status="OPEN",
        config=cfg,
    )
    assert 0 <= res["risk_score"] <= 100
    assert res["is_default"] is True
    assert res["channel"] == "FIELD_AGENT"


def test_ana_03_empty_db_overview_returns_zero_without_500():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    db.add(User(id="usr-exec-empty", username="exec-empty", name="Exec", role="EXEC", active=True))
    db.commit()
    db.close()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        res = c.get("/api/analytics/overview", headers={"X-User-Role": "EXEC"})
        assert res.status_code == 200
        assert res.json()["total_cases"] == 0
    app.dependency_overrides.clear()
