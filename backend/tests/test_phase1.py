from pathlib import Path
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


def test_login_all_four_roles(client: TestClient):
    for role in ("AGENT", "L1_MGR", "L2_MGR", "EXEC"):
        res = client.get("/api/auth/me", headers={"X-User-Role": role})
        assert res.status_code == 200
        data = res.json()
        assert data["role"] == role
        assert "id" in data


def test_idor_agent_cannot_read_other_agent_case(client: TestClient):
    agent1_cases = client.get("/api/cases", headers={"X-User-Id": "usr-agent-1"}).json()
    all_cases = client.get("/api/cases", headers={"X-User-Role": "L1_MGR"}).json()

    agent1_ids = {c["id"] for c in agent1_cases}
    other_case = next(c for c in all_cases if c["id"] not in agent1_ids)

    res = client.get(f"/api/cases/{other_case['id']}", headers={"X-User-Id": "usr-agent-1"})
    assert res.status_code in (403, 404)


def test_csv_dedupe_20_rows_19_created_1_duplicate(client: TestClient):
    csv_path = Path(__file__).resolve().parents[2] / "db" / "seed" / "sample_cases.csv"
    with csv_path.open("rb") as f:
        res = client.post(
            "/api/cases/intake/csv",
            files={"file": ("sample_cases.csv", f, "text/csv")},
            headers={"X-User-Role": "L1_MGR"},
        )
    assert res.status_code == 200
    data = res.json()
    assert data["created_count"] == 19
    assert data["duplicate_count"] == 1
    assert data["rejected_duplicates"][0]["account_no"] == "LN-1001"


def test_audit_hash_chain_verification(client: TestClient):
    res = client.get("/api/admin/audit/verify-chain", headers={"X-User-Role": "EXEC"})
    assert res.status_code == 200
    data = res.json()
    assert data["valid"] is True
    assert data["checked_count"] > 0
    assert data["head_hash"] is not None


def test_scoring_allocation_and_config_update(client: TestClient):
    cases = client.get("/api/cases", headers={"X-User-Role": "L1_MGR"}).json()
    assert len(cases) > 0
    assert isinstance(cases[0]["risk_reasons"], list)
    assert cases[0]["channel"] in ("FIELD_AGENT", "DIGITAL_NUDGE", "FIELD", "DIGITAL")

    # Reassign with mandatory reason
    target_case = cases[0]
    reassign_res = client.post(
        f"/api/cases/{target_case['id']}/reassign",
        json={"agent_id": "usr-agent-2", "reason": "Workload balancing"},
        headers={"X-User-Role": "L1_MGR"},
    )
    assert reassign_res.status_code == 200
    assert reassign_res.json()["assigned_agent_id"] == "usr-agent-2"

    # Config GET & PATCH
    cfg_get = client.get("/api/admin/config", headers={"X-User-Role": "L1_MGR"})
    assert cfg_get.status_code == 200
    cfg_patch = client.patch(
        "/api/admin/config",
        json={"default_emi_threshold": 3},
        headers={"X-User-Role": "EXEC"},
    )
    assert cfg_patch.status_code == 200
    assert cfg_patch.json()["default_emi_threshold"] == 3
