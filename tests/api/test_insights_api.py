from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from paisa_pilot.api import create_app
from paisa_pilot.api.deps import get_classifier, get_conn, get_writer
from paisa_pilot.api.insights import as_json
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.insights.coverage import Gap
from paisa_pilot.insights.paragraph import numbers_in
from paisa_pilot.insights.summary import SmallLeaks

YESTERDAY = date.today() - timedelta(days=1)
LAST_MONTH = (YESTERDAY.replace(day=1) - timedelta(days=1)).replace(day=1)


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


def test_as_json_turns_paise_into_rupee_text():
    assert as_json(Gap("a", date(2026, 10, 1), date(2026, 10, 31))) == {
        "account": "a",
        "start": "2026-10-01",
        "end": "2026-10-31",
    }
    leaks = as_json(SmallLeaks(50_000, 2, 12_345, 10, False))
    assert leaks == {
        "limit_rupees": "500.00",
        "transactions": 2,
        "total_rupees": "123.45",
        "share_pct": 10,
        "flagged": False,
    }
    assert as_json([Decimal("12.3"), None, (1, 2)]) == ["12.3", None, [1, 2]]


@pytest.mark.parametrize("month", ["2026-13", "nov", "2026-1", "2026-00"])
def test_summary_bad_month_is_422(unit_client, month):
    assert unit_client.get(f"/insights/summary/{month}").status_code == 422


@pytest.mark.integration
def test_empty_database_is_404(client, conn):
    wipe(conn)
    assert client.get("/insights/spending").json() == {"detail": "no transactions yet"}
    response = client.get("/insights/summary/2026-11")
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "no transactions in 2026-11"},
    )
    assert client.get("/insights/coverage").json() == []


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    return conn


@pytest.mark.integration
def test_spending_endpoint_sends_rupee_text(client, priya_db):
    body = client.get("/insights/spending").json()
    assert body["data_to"] == YESTERDAY.isoformat()
    assert not [key for key in keys(body) if key.endswith("_paise")]
    assert "food" in [line["category"] for line in body["lines"]]
    assert isinstance(body["spent_rupees"], str)


@pytest.mark.integration
def test_coverage_endpoint(client, priya_db):
    [account] = client.get("/insights/coverage").json()
    assert (account["account"], account["gaps"], account["stale"]) == ("priya-savings", [], False)


@pytest.mark.integration
def test_summary_without_paragraph(client, priya_db):
    body = client.get(f"/insights/summary/{LAST_MONTH:%Y-%m}").json()
    assert body["complete"] is True and body["gaps"] == []
    assert body["paragraph"] == {"text": None, "status": "not_requested"}
    assert not [key for key in keys(body) if key.endswith("_paise")]


@pytest.mark.integration
def test_summary_paragraph_not_configured(client, priya_db):
    body = client.get(f"/insights/summary/{LAST_MONTH:%Y-%m}?paragraph=true").json()
    assert body["paragraph"] == {"text": None, "status": "not_configured"}


@pytest.mark.integration
def test_summary_paragraph_checked_with_stub_writer(priya_db):
    def writer(facts, note):
        return f"Spending reached ₹{max(numbers_in(facts))}."

    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: priya_db
    app.dependency_overrides[get_classifier] = lambda: None
    app.dependency_overrides[get_writer] = lambda: writer
    with TestClient(app) as client:
        body = client.get(f"/insights/summary/{LAST_MONTH:%Y-%m}?paragraph=true").json()
    assert body["paragraph"]["status"] == "checked"
    assert body["paragraph"]["text"].startswith("Spending reached ₹")


@pytest.mark.integration
def test_summary_survives_a_failing_model(priya_db):
    def writer(facts, note):
        raise TimeoutError("model did not answer")

    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: priya_db
    app.dependency_overrides[get_classifier] = lambda: None
    app.dependency_overrides[get_writer] = lambda: writer
    with TestClient(app) as client:
        response = client.get(f"/insights/summary/{LAST_MONTH:%Y-%m}?paragraph=true")
    assert response.status_code == 200
    assert response.json()["paragraph"] == {"text": None, "status": "failed"}
    assert response.json()["spending_rupees"]
