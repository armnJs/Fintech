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


def test_quiet_hours_and_weekly_frequency_cap(client: TestClient):
    # Set simulated hour to 20 (within 19:00-08:00 IST quiet hours)
    cfg = client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": 20},
        headers={"X-User-Role": "EXEC"},
    )
    assert cfg.status_code == 200
    assert cfg.json()["currently_in_quiet_hours"] is True

    blocked = client.post(
        "/api/nudges/send",
        json={"case_id": "case-009", "channel": "WHATSAPP"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert blocked.status_code == 200
    assert blocked.json()["status"] == "BLOCKED"
    assert "Quiet Hours" in blocked.json()["blocked_reason"]

    # Switch to 10:00 IST and exhaust weekly cap (max 3/week, case-009 has 1 seeded)
    client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": 10},
        headers={"X-User-Role": "EXEC"},
    )
    assert client.post("/api/nudges/send", json={"case_id": "case-009", "channel": "SMS"}, headers={"X-User-Role": "L1_MGR"}).json()["status"] == "SENT"
    assert client.post("/api/nudges/send", json={"case_id": "case-009", "channel": "EMAIL"}, headers={"X-User-Role": "L1_MGR"}).json()["status"] == "SENT"

    cap_blocked = client.post(
        "/api/nudges/send",
        json={"case_id": "case-009", "channel": "WHATSAPP"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert cap_blocked.status_code == 200
    assert cap_blocked.json()["status"] == "BLOCKED"
    assert "Frequency Cap" in cap_blocked.json()["blocked_reason"]


def test_payment_initiation_webhook_and_duplicate_replay(client: TestClient):
    init = client.post(
        "/api/payments/initiate",
        json={"case_id": "case-005", "amount": 28000, "method": "UPI"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert init.status_code == 200
    txn_id = init.json()["gateway_txn_id"]

    wh1 = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})
    assert wh1.status_code == 200
    assert wh1.json()["status"] == "CONFIRMED"
    assert wh1.json()["case_status"] == "PAID"
    assert wh1.json()["receipt_no"].startswith("RCPT-RIQ-")

    # Duplicate replay rejected without double posting
    wh2 = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})
    assert wh2.status_code == 409


def test_simulate_next_day_breaks_ptp_and_escalates(client: TestClient):
    res = client.post("/api/payments/simulate-next-day", headers={"X-User-Role": "L1_MGR"})
    assert res.status_code == 200
    data = res.json()
    assert data["broken_ptp_count"] >= 1
    assert any(e["account_no"] == "LN-IN-1002" for e in data["escalations"])

    case2 = client.get("/api/cases/case-002", headers={"X-User-Role": "EXEC"}).json()
    assert case2["status"] == "ESCALATED"
