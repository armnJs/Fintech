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
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_login_and_bearer_me(client):
    res = client.post(
        "/api/auth/login",
        json={"email_or_username": "ananya.rao", "password": "RecoverIQ@2026"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["token_type"] == "bearer"
    token = body["access_token"]
    assert token
    assert body["user"]["username"] == "ananya.rao"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["username"] == "ananya.rao"
    assert me.json()["role"] == "EXEC"


def test_login_wrong_password_returns_401(client):
    res = client.post(
        "/api/auth/login",
        json={"email_or_username": "ananya.rao", "password": "WrongPassword!"},
    )
    assert res.status_code == 401


def test_tampered_jwt_returns_401(client):
    res = client.post(
        "/api/auth/login",
        json={"email_or_username": "arjun.mehta", "password": "RecoverIQ@2026"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    parts = token.split(".")
    tampered_sig = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
    tampered_token = f"{parts[0]}.{parts[1]}.{tampered_sig}"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {tampered_token}"})
    assert me.status_code == 401


def test_demo_reset_blocked_in_production(client, monkeypatch):
    monkeypatch.setenv("ENV", "production")
    res = client.post("/api/admin/demo-reset", headers={"X-User-Role": "EXEC"})
    assert res.status_code == 403


def test_demo_mode_disabled_requires_bearer(client, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    res = client.get("/api/auth/me", headers={"X-User-Role": "EXEC"})
    assert res.status_code == 401
