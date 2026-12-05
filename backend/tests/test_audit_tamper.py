import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import AuditLog
from app.services.seed import seed_database


@pytest.fixture()
def db_and_client():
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
        yield TestingSessionLocal, c
    app.dependency_overrides.clear()


def test_aud_02_tampering_detected_by_verify_chain(db_and_client):
    SessionLocal, client = db_and_client
    ok = client.get("/api/admin/audit/verify-chain", headers={"X-User-Role": "EXEC"})
    assert ok.status_code == 200
    assert ok.json()["valid"] is True

    db = SessionLocal()
    first = db.query(AuditLog).order_by(AuditLog.timestamp.asc(), AuditLog.id.asc()).first()
    assert first.prev_hash == "GENESIS"
    first.action = "TAMPERED_ACTION"
    db.commit()
    db.close()

    tampered = client.get("/api/admin/audit/verify-chain", headers={"X-User-Role": "EXEC"})
    assert tampered.status_code == 200
    assert tampered.json()["valid"] is False
    assert tampered.json()["reason"] == "row_hash_mismatch"


def test_aud_08_agent_forbidden_on_audit_verify(db_and_client):
    _, client = db_and_client
    res = client.get("/api/admin/audit/verify-chain", headers={"X-User-Role": "AGENT"})
    assert res.status_code == 403
