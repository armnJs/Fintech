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


def test_rbac_phone_masking_and_least_privilege(client: TestClient):
    exec_cases = client.get("/api/cases", headers={"X-User-Role": "EXEC"}).json()
    l1_cases = client.get("/api/cases", headers={"X-User-Role": "L1_MGR"}).json()
    agent_cases = client.get("/api/cases", headers={"X-User-Id": "usr-agent-1"}).json()

    assert len(exec_cases) >= 20
    assert exec_cases[0]["phone_masked"].endswith("(Masked)")
    assert "••••" in l1_cases[0]["phone_masked"]
    assert 0 < len(agent_cases) < len(exec_cases)

    # Agent cannot ingest CSV or reassign cases
    forbidden_csv = client.post("/api/cases/intake/sample", headers={"X-User-Id": "usr-agent-1"})
    assert forbidden_csv.status_code == 403


def test_sample_csv_intake_dedup_and_routing(client: TestClient):
    res = client.post("/api/cases/intake/sample", headers={"X-User-Role": "L1_MGR"})
    assert res.status_code == 200
    data = res.json()
    assert data["created_count"] == 20
    assert data["duplicate_count"] == 1
    assert data["rejected_duplicates"][0]["account_no"] == "LN-CSV-2005"

    # Second upload of same CSV rejects all 21 rows cleanly
    res2 = client.post("/api/cases/intake/sample", headers={"X-User-Role": "L1_MGR"})
    assert res2.status_code == 200
    assert res2.json()["created_count"] == 0
    assert res2.json()["duplicate_count"] == 21


def test_compliance_quiet_hours_and_frequency_cap(client: TestClient):
    # Force simulated hour to 22:00 IST (within 19:00-08:00 quiet hours)
    patch = client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": 22},
        headers={"X-User-Role": "EXEC"},
    )
    assert patch.status_code == 200
    assert patch.json()["currently_in_quiet_hours"] is True

    # Nudge should be blocked & logged
    blocked = client.post(
        "/api/nudges/send",
        json={"case_id": "case-009", "channel": "WHATSAPP"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "BLOCKED"
    assert "Quiet Hours" in blocked.json()["blocked_reason"]

    # Switch to 11:00 IST (permitted) and test frequency cap (max 3/week, case-009 already has 1 seeded)
    client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": 11},
        headers={"X-User-Role": "EXEC"},
    )
    s1 = client.post("/api/nudges/send", json={"case_id": "case-009", "channel": "SMS"}, headers={"X-User-Role": "L1_MGR"})
    s2 = client.post("/api/nudges/send", json={"case_id": "case-009", "channel": "EMAIL"}, headers={"X-User-Role": "L1_MGR"})
    assert s1.json()["status"] == "SENT"
    assert s2.json()["status"] == "SENT"

    # 4th nudge in 7 days must be blocked by Frequency Cap
    s4 = client.post("/api/nudges/send", json={"case_id": "case-009", "channel": "WHATSAPP"}, headers={"X-User-Role": "L1_MGR"})
    assert s4.json()["status"] == "BLOCKED"
    assert "Frequency Cap" in s4.json()["blocked_reason"]


def test_offline_sync_uuid_idempotency_and_multilingual_sentiment(client: TestClient):
    ev_uuid = str(uuid.uuid4())
    ptp_uuid = str(uuid.uuid4())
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
                    "note_text": "कल पगार आने पर भर दूंगा",
                    "note_language": "hi",
                },
            },
            {
                "kind": "PTP",
                "payload": {
                    "client_event_uuid": ptp_uuid,
                    "case_id": "case-001",
                    "promised_amount": 18500,
                    "promised_date": (date.today() + timedelta(days=2)).isoformat(),
                },
            },
        ]
    }

    r1 = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    assert r1.status_code == 200
    assert r1.json()["synced_count"] == 2
    assert r1.json()["deduplicated_count"] == 0

    # Re-sending identical offline queue does NOT duplicate
    r2 = client.post("/api/agent/offline-sync", json=batch, headers={"X-User-Id": "usr-agent-1"})
    assert r2.status_code == 200
    assert r2.json()["synced_count"] == 0
    assert r2.json()["deduplicated_count"] == 2

    detail = client.get("/api/cases/case-001", headers={"X-User-Role": "EXEC"}).json()
    assert detail["sentiment_label"] == "POSITIVE"
    assert detail["status"] == "PTP_LOGGED"


def test_payment_webhook_confirmation_and_double_posting_prevention(client: TestClient):
    init = client.post(
        "/api/payments/initiate",
        json={"case_id": "case-005", "amount": 28000, "method": "UPI"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert init.status_code == 200
    txn_id = init.json()["gateway_txn_id"]

    # Case must NOT be PAID before webhook
    before = client.get("/api/cases/case-005", headers={"X-User-Role": "EXEC"}).json()
    assert before["status"] != "PAID"

    # First webhook confirms & issues receipt
    wh1 = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})
    assert wh1.status_code == 200
    assert wh1.json()["status"] == "CONFIRMED"
    assert wh1.json()["case_status"] == "PAID"
    assert wh1.json()["receipt_no"].startswith("RCPT-RIQ-")

    # Duplicate webhook is rejected with 409
    wh2 = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})
    assert wh2.status_code == 409


def test_simulate_next_day_broken_ptp_escalation(client: TestClient):
    res = client.post("/api/payments/simulate-next-day", headers={"X-User-Role": "L1_MGR"})
    assert res.status_code == 200
    data = res.json()
    assert data["broken_ptp_count"] >= 1
    assert any(e["account_no"] == "LN-IN-1002" for e in data["escalations"])

    case2 = client.get("/api/cases/case-002", headers={"X-User-Role": "EXEC"}).json()
    assert case2["status"] == "ESCALATED"
