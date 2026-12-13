from contextlib import nullcontext
from datetime import date

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.mcp.insights_server import NO_DATA, build_insights_server

pytestmark = pytest.mark.anyio

END = date(2026, 12, 20)
TOOLS = {
    "spending_this_month",
    "monthly_summary",
    "subscriptions",
    "odd_charges",
    "loans",
    "emergency_cover",
    "forecast",
    "who_owes_me",
    "missing_statements",
}


@pytest.fixture
def anyio_backend():
    return "asyncio"


def server_on(conn):
    return build_insights_server(connect=lambda: nullcontext(conn), today=lambda: END)


@pytest.fixture
def priya_conn(conn):
    wipe(conn)
    seed_demo(conn, generate(END))
    return conn


async def call(server, name, **arguments):
    async with Client(server) as client:
        return (await client.call_tool(name, arguments)).structured_content


def keys_ending_paise(value) -> list[str]:
    if isinstance(value, dict):
        found = [k for k in value if k.endswith("_paise")]
        return found + [k for v in value.values() for k in keys_ending_paise(v)]
    if isinstance(value, list):
        return [k for v in value for k in keys_ending_paise(v)]
    return []


async def test_lists_nine_read_only_tools():
    async with Client(build_insights_server()) as client:
        tools = await client.list_tools()
    assert {t.name for t in tools} == TOOLS
    assert all(t.annotations.read_only_hint for t in tools)


@pytest.mark.integration
async def test_spending_shows_food_nudge(priya_conn):
    result = await call(server_on(priya_conn), "spending_this_month")
    food = next(line for line in result["lines"] if line["category"] == "food")
    assert food["nudge_ready"] is True


@pytest.mark.integration
async def test_monthly_summary_november(priya_conn):
    result = await call(server_on(priya_conn), "monthly_summary", month="2026-11")
    assert result["complete"] is True


@pytest.mark.integration
async def test_bad_month_is_tool_error(priya_conn):
    with pytest.raises(ToolError, match="2026-11"):
        await call(server_on(priya_conn), "monthly_summary", month="2026-13")


@pytest.mark.integration
async def test_forecast_and_bills_present(priya_conn):
    result = await call(server_on(priya_conn), "forecast")
    assert "no_data" not in result
    assert result["card_bills_tracked"] is True


@pytest.mark.integration
async def test_list_tools_give_counts(priya_conn):
    server = server_on(priya_conn)
    odd = await call(server, "odd_charges")
    assert odd["count"] == len(odd["alerts"]) and odd["count"] > 0
    subs = await call(server, "subscriptions")
    assert subs["count"] == len(subs["active"]) and subs["count"] > 0
    owed = await call(server, "who_owes_me")
    assert owed["count"] == sum(1 for i in owed["ious"] if i["outstanding_rupees"] != "0.00")
    loans = await call(server, "loans")
    assert loans["count"] == len(loans["loans"])
    missing = await call(server, "missing_statements")
    assert missing["count"] == sum(1 for a in missing["accounts"] if a["gaps"] or a["stale"])


@pytest.mark.integration
async def test_no_paise_keys_anywhere(priya_conn):
    server = server_on(priya_conn)
    for name in TOOLS:
        arguments = {"month": "2026-11"} if name == "monthly_summary" else {}
        result = await call(server, name, **arguments)
        assert keys_ending_paise(result) == [], name


@pytest.mark.integration
async def test_empty_database_gives_no_data(conn):
    wipe(conn)
    server = server_on(conn)
    assert await call(server, "spending_this_month") == NO_DATA
    assert await call(server, "forecast") == NO_DATA
