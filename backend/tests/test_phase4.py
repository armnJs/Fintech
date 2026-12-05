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


def test_analytics_overview_leaderboard_sentiment_geo_and_field_map(client: TestClient):
    for role in ("L1_MGR", "L2_MGR", "EXEC"):
        ov = client.get("/api/analytics/overview", headers={"X-User-Role": role})
        assert ov.status_code == 200
        assert "total_cases" in ov.json()

        lb = client.get("/api/analytics/leaderboard", headers={"X-User-Role": role})
        assert lb.status_code == 200
        assert isinstance(lb.json(), list)

        sg = client.get("/api/analytics/sentiment-geo", headers={"X-User-Role": role})
        assert sg.status_code == 200
        assert isinstance(sg.json(), dict)

        fm = client.get("/api/analytics/field-map", headers={"X-User-Role": role})
        assert fm.status_code == 200
        assert isinstance(fm.json(), list)


def test_learning_review_role_scoping(client: TestClient):
    learning = client.get("/api/analytics/learning", headers={"X-User-Role": "L1_MGR"})
    assert learning.status_code == 200
    events = learning.json()["events"]
    assert isinstance(events, list)

    if events:
        ev_id = events[0]["id"]
        # AGENT cannot review learning events
        forbidden = client.post(
            f"/api/analytics/learning/{ev_id}/review",
            headers={"X-User-Id": "usr-agent-1"},
        )
        assert forbidden.status_code == 403

        # L1_MGR can review
        ok = client.post(
            f"/api/analytics/learning/{ev_id}/review",
            headers={"X-User-Role": "L1_MGR"},
        )
        assert ok.status_code == 200
