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
    "role,method,path,body,expected_status",
    [
        ("AGENT", "POST", "/api/cases/intake/sample", None, 403),
        ("AGENT", "POST", "/api/cases/case-001/reassign", {"agent_id": "usr-agent-2", "reason": "test"}, 403),
        ("AGENT", "PATCH", "/api/admin/config", {"default_emi_threshold": 3}, 403),
        ("L1_MGR", "PATCH", "/api/admin/config", {"default_emi_threshold": 3}, 403),
        ("L2_MGR", "PATCH", "/api/admin/config", {"default_emi_threshold": 3}, 403),
        ("EXEC", "PATCH", "/api/admin/config", {"default_emi_threshold": 3}, 200),
        ("AGENT", "POST", "/api/admin/demo-reset", None, 403),
        ("L1_MGR", "POST", "/api/admin/demo-reset", None, 403),
        ("L2_MGR", "POST", "/api/admin/demo-reset", None, 403),
        ("EXEC", "POST", "/api/admin/demo-reset", None, 200),
        ("AGENT", "GET", "/api/admin/audit/verify-chain", None, 403),
    ],
)
def test_rbac_matrix(client: TestClient, role: str, method: str, path: str, body, expected_status: int):
    res = client.request(method, path, json=body, headers={"X-User-Role": role})
    assert res.status_code == expected_status
