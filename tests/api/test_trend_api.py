from datetime import date, timedelta
from decimal import Decimal

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.insights.data import previous_months
from paisa_pilot.insights.reports import spending_now, summary_of
from paisa_pilot.jsonable import as_json

YESTERDAY = date.today() - timedelta(days=1)


@pytest.mark.integration
def test_trend_priya(client, conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    response = client.get("/insights/trend", params={"months": 6})
    assert response.status_code == 200
    months = response.json()["months"]
    current = spending_now(conn, date.today()).month
    expected = [
        m
        for m in [*reversed(previous_months(current, 5)), current]
        if summary_of(conn, m, date.today()) is not None
    ]
    days = [date.fromisoformat(m["month"]) for m in months]
    assert days == expected
    assert days[-1] == current
    for item in months:
        assert Decimal(item["income_rupees"]) - Decimal(item["spending_rupees"]) == Decimal(
            item["kept_rupees"]
        )
        summary = summary_of(conn, date.fromisoformat(item["month"]), date.today())
        expected = [
            {"category": line.category, "total_rupees": as_json(line)["total_rupees"]}
            for line in summary.lines
            if line.counted
        ]
        assert item["lines"] == expected
        totals = [Decimal(line["total_rupees"]) for line in item["lines"]]
        assert totals == sorted(totals, reverse=True)


@pytest.mark.integration
def test_trend_empty(client, conn):
    wipe(conn)
    response = client.get("/insights/trend")
    assert (response.status_code, response.json()) == (200, {"months": []})


@pytest.mark.parametrize("months", [0, 13])
def test_trend_months_out_of_range_is_422(unit_client, months):
    assert unit_client.get("/insights/trend", params={"months": months}).status_code == 422
