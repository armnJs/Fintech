from datetime import date, timedelta
import uuid
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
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


def test_sync_push_idempotency_replay_x3(client: TestClient):
    ev_uuid = str(uuid.uuid4())
    batch = {
        "items": [
            {
                "kind": "CHECK_IN",
                "payload": {
                    "client_event_uuid": ev_uuid,
                    "case_id": "case-001",
                    "visit_type": "FIELD_VISIT",
                    "gps_lat": 19.0176,
                    "gps_lng": 72.8562,
                    "note_text": "Customer promised payment next week",
                },
            }
        ]
    }
    r1 = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    r2 = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    r3 = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    assert r1.status_code == 200
    assert r1.json()["synced_count"] == 1
    assert r2.json()["synced_count"] == 0
    assert r2.json()["deduplicated_count"] == 1
    assert r3.json()["synced_count"] == 0
    assert r3.json()["deduplicated_count"] == 1


def test_ptp_creation_and_past_date_rejection(client: TestClient):
    past = (date.today() - timedelta(days=2)).isoformat()
    future = (date.today() + timedelta(days=5)).isoformat()

    bad = client.post(
        "/api/agent/ptp",
        json={
            "client_event_uuid": str(uuid.uuid4()),
            "case_id": "case-001",
            "promised_amount": 5000,
            "promised_date": past,
        },
        headers={"X-User-Id": "usr-agent-1"},
    )
    assert bad.status_code == 422

    good = client.post(
        "/api/agent/ptp",
        json={
            "client_event_uuid": str(uuid.uuid4()),
            "case_id": "case-001",
            "promised_amount": 5000,
            "promised_date": future,
        },
        headers={"X-User-Id": "usr-agent-1"},
    )
    assert good.status_code == 200
    assert good.json()["status"] == "PENDING"


def test_dispute_raise_sets_status_disputed_and_pauses_nudges(client: TestClient):
    res = client.post(
        "/api/cases/case-002/dispute",
        json={"reason": "Borrower claims duplicate debit"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "DISPUTED"

    nudge = client.post(
        "/api/nudges/send",
        json={"case_id": "case-002", "channel": "WHATSAPP"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert nudge.status_code == 200
    assert nudge.json()["status"] == "BLOCKED"


def test_sentiment_aggregation_updates_on_note(client: TestClient):
    res = client.post(
        "/api/agent/checkin",
        json={
            "client_event_uuid": str(uuid.uuid4()),
            "case_id": "case-001",
            "visit_type": "FIELD_VISIT",
            "note_text": "Borrower said cannot pay and will dispute",
        },
        headers={"X-User-Id": "usr-agent-1"},
    )
    assert res.status_code == 200
    assert res.json()["sentiment_label"] == "NEGATIVE"

    overview = client.get("/api/analytics/overview", headers={"X-User-Role": "L1_MGR"})
    assert overview.status_code == 200


def test_phone_masking_and_sse_stream(client: TestClient):
    exec_cases = client.get("/api/cases", headers={"X-User-Role": "EXEC"}).json()
    agent_cases = client.get("/api/cases", headers={"X-User-Id": "usr-agent-1"}).json()
    assert exec_cases[0]["phone_masked"].endswith("(Masked)")
    assert not agent_cases[0]["phone_masked"].endswith("(Masked)")

    stream = client.get("/api/stream?once=true")
    assert stream.status_code == 200
    assert "text/event-stream" in stream.headers["content-type"]
    assert "connected" in stream.text
