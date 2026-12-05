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


def test_pay_09_partial_payment_reduces_outstanding_not_paid(client: TestClient):
    before = client.get("/api/cases/case-005", headers={"X-User-Role": "EXEC"}).json()
    partial_amt = round(before["overdue_amount"] / 2, 2)

    init = client.post(
        "/api/payments/initiate",
        json={"case_id": "case-005", "amount": partial_amt, "method": "UPI"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert init.status_code == 200
    txn_id = init.json()["gateway_txn_id"]

    wh = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "CONFIRMED"})
    assert wh.status_code == 200
    after = client.get("/api/cases/case-005", headers={"X-User-Role": "EXEC"}).json()
    assert after["overdue_amount"] < before["overdue_amount"]
    assert after["status"] != "PAID"


def test_pay_12_failed_payment_leaves_case_unchanged(client: TestClient):
    before = client.get("/api/cases/case-005", headers={"X-User-Role": "EXEC"}).json()
    init = client.post(
        "/api/payments/initiate",
        json={"case_id": "case-005", "amount": 1000, "method": "UPI"},
        headers={"X-User-Role": "L1_MGR"},
    )
    txn_id = init.json()["gateway_txn_id"]

    wh = client.post("/api/payments/webhook", json={"gateway_txn_id": txn_id, "status": "FAILED"})
    assert wh.status_code == 200
    assert wh.json()["status"] == "FAILED"

    after = client.get("/api/cases/case-005", headers={"X-User-Role": "EXEC"}).json()
    assert after["status"] == before["status"]
    assert after["overdue_amount"] == before["overdue_amount"]


def test_pay_13_no_client_path_to_set_paid_directly(client: TestClient):
    res = client.patch(
        "/api/cases/case-005",
        json={"status": "PAID"},
        headers={"X-User-Role": "EXEC"},
    )
    assert res.status_code in (404, 405)
