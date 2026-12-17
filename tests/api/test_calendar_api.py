import re
from datetime import date, timedelta

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe

YESTERDAY = date.today() - timedelta(days=1)
TWO_DECIMALS = re.compile(r"^-?\d+\.\d{2}$")


@pytest.mark.integration
def test_calendar_api_priya(client, conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    response = client.get(f"/insights/calendar/{YESTERDAY:%Y-%m}")
    assert response.status_code == 200
    body = response.json()
    data_to = date.fromisoformat(body["data_to"])
    assert len(body["days"]) > 27
    for day in body["days"]:
        if date.fromisoformat(day["day"]) > data_to:
            assert day["spent_rupees"] is None
        else:
            assert TWO_DECIMALS.match(day["spent_rupees"])
        for event in day["events"]:
            assert event["amount_rupees"] is None or TWO_DECIMALS.match(event["amount_rupees"])
    assert TWO_DECIMALS.match(body["spent_rupees"])


@pytest.mark.integration
def test_calendar_api_no_data_is_404(client, conn):
    wipe(conn)
    response = client.get("/insights/calendar/2026-11")
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "no statements cover 2026-11"},
    )


def test_calendar_bad_month_is_422(unit_client):
    assert unit_client.get("/insights/calendar/2026-13").status_code == 422


@pytest.mark.integration
def test_calendar_months_outside_the_data_are_404(client, conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    assert client.get("/insights/calendar/2001-01").status_code == 404
    assert client.get("/insights/calendar/2999-01").status_code == 404
