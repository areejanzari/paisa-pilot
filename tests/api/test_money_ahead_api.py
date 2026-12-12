from datetime import date, timedelta

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe

pytestmark = pytest.mark.integration

YESTERDAY = date.today() - timedelta(days=1)


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    return conn


def no_paise(value):
    if isinstance(value, dict):
        return all(not key.endswith("_paise") and no_paise(v) for key, v in value.items())
    if isinstance(value, list):
        return all(no_paise(v) for v in value)
    return True


def test_emergency_cover_endpoint(client, priya_db):
    response = client.get("/insights/emergency-cover")
    assert response.status_code == 200
    body = response.json()
    assert no_paise(body)
    assert body["target_months"] == 6
    assert len(body["months_used"]) == 3
    assert body["balances"][0]["account"] == "priya-savings"
    assert "." in body["cover_months"]


def test_forecast_endpoint(client, priya_db):
    response = client.get("/insights/forecast")
    assert response.status_code == 200
    body = response.json()
    assert no_paise(body)
    assert body["salary_day_source"] == "history"
    assert body["card_bills_tracked"] is False
    assert body["salary_date"].endswith("-01")
    assert all(e["category"] != "card_payment" for e in body["expected"])


def test_empty_database_is_404(client, conn):
    wipe(conn)
    assert client.get("/insights/emergency-cover").status_code == 404
    assert client.get("/insights/forecast").status_code == 404
