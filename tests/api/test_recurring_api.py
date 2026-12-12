from datetime import date, timedelta

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe

pytestmark = pytest.mark.integration

YESTERDAY = date.today() - timedelta(days=1)


def keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from keys(item)


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    return conn


def test_subscriptions_endpoint(client, priya_db):
    body = client.get("/insights/subscriptions").json()
    subs = body["subscriptions"]
    assert len(subs["active"]) == 7
    assert isinstance(subs["monthly_total_rupees"], str)
    assert not [key for key in keys(body) if key.endswith("_paise")]


def test_empty_database(client, conn):
    wipe(conn)
    assert client.get("/insights/subscriptions").status_code == 404
    assert client.get("/insights/odd-charges").json() == []
    assert client.get("/loans").json() == {"loans": [], "proposals": []}


def test_dismiss_hides_an_alert(client, priya_db):
    alerts = client.get("/insights/odd-charges").json()
    duplicate = next(a for a in alerts if a["kind"] == "duplicate")
    response = client.post(f"/insights/odd-charges/{duplicate['key']}/dismiss")
    assert response.status_code == 204
    keys_now = [a["key"] for a in client.get("/insights/odd-charges").json()]
    assert duplicate["key"] not in keys_now
    assert client.post("/insights/odd-charges/duplicate:0/dismiss").status_code == 404
