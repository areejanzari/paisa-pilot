import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from paisa_pilot.api import app
from paisa_pilot.db import get_engine


def test_health_reports_503_when_database_is_unreachable():
    # Nothing listens on port 1, so every connection attempt fails fast.
    dead_engine = create_engine(
        "postgresql+psycopg://user:pw@127.0.0.1:1/none",
        connect_args={"connect_timeout": 1},
    )
    app.dependency_overrides[get_engine] = lambda: dead_engine
    try:
        response = TestClient(app).get("/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "down"}


@pytest.mark.integration
def test_health_reports_ok_when_database_is_up():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}
