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


@pytest.mark.parametrize(
    "hour,expected_status",
    [
        (7, "BLOCKED"),
        (8, "SENT"),
        (18, "SENT"),
        (19, "BLOCKED"),
    ],
)
def test_cmp_02_to_05_quiet_hour_boundaries(client: TestClient, hour: int, expected_status: str):
    cfg = client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": hour},
        headers={"X-User-Role": "EXEC"},
    )
    assert cfg.status_code == 200

    res = client.post(
        "/api/nudges/send",
        json={"case_id": "case-009", "channel": "SMS"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert res.status_code == 200
    assert res.json()["status"] == expected_status


def test_cmp_10_settled_paid_account_blocked(client: TestClient):
    client.patch(
        "/api/admin/config",
        json={"simulated_hour_override": 11},
        headers={"X-User-Role": "EXEC"},
    )
    # Settle case-005 via payment + webhook
    init = client.post(
        "/api/payments/initiate",
        json={"case_id": "case-005", "amount": 500000, "method": "UPI"},
        headers={"X-User-Role": "L1_MGR"},
    )
    txn_id = init.json()["gateway_txn_id"]
    client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})

    nudge = client.post(
        "/api/nudges/send",
        json={"case_id": "case-005", "channel": "WHATSAPP"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert nudge.status_code == 200
    assert nudge.json()["status"] == "BLOCKED"
