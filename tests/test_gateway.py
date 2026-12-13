import json
import logging
from contextlib import nullcontext
from datetime import date

import pytest
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError

from paisa_pilot.mcp.finance_server import build_finance_server
from paisa_pilot.mcp.gateway import ALLOWED_TOOLS, build_gateway
from paisa_pilot.mcp.gateway import gateway as real_gateway
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.repository import save_statement

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def demo_server() -> FastMCP:
    """A stand-in server with one allowed tool and one that must stay unreachable."""
    server = FastMCP("demo")

    @server.tool
    def echo(text: str) -> str:
        """Return the text."""
        return text

    @server.tool
    def delete_everything() -> str:
        """A dangerous tool that is not on the allowlist."""
        return "deleted"

    return server


@pytest.fixture
def gateway():
    return build_gateway({"demo": demo_server()}, allowed={"demo_echo"})


async def test_only_allowed_tools_are_listed(gateway):
    async with Client(gateway) as client:
        names = [t.name for t in await client.list_tools()]

    assert names == ["demo_echo"]


async def test_a_tool_not_on_the_allowlist_cannot_be_called_by_name(gateway):
    async with Client(gateway) as client:
        with pytest.raises(ToolError, match="not allowed"):
            await client.call_tool("demo_delete_everything", {})


async def test_results_are_masked_before_leaving_the_gateway(gateway):
    async with Client(gateway) as client:
        result = await client.call_tool("demo_echo", {"text": "UPI/ravi@okaxis 9876543210"})

    assert result.data == "UPI/ra***@okaxis XXXXXX3210"


async def test_every_call_is_audited_without_argument_values(gateway, caplog):
    caplog.set_level(logging.INFO, logger="paisa_pilot.audit")

    async with Client(gateway) as client:
        await client.call_tool("demo_echo", {"text": "secret text"})
        with pytest.raises(ToolError):
            await client.call_tool("demo_delete_everything", {})

    entries = [json.loads(r.message) for r in caplog.records if r.name == "paisa_pilot.audit"]
    assert [(e["tool"], e["outcome"]) for e in entries] == [
        ("demo_echo", "ok"),
        ("demo_delete_everything", "error"),  # refused calls are audited too
    ]
    assert entries[0]["arguments"] == ["text"]
    assert "secret text" not in caplog.text


async def test_every_allowed_tool_exists():
    # A typo in ALLOWED_TOOLS would silently hide a tool; this catches it.
    async with Client(real_gateway) as client:
        names = {t.name for t in await client.list_tools()}

    assert names == ALLOWED_TOOLS


@pytest.mark.integration
async def test_real_transactions_come_through_the_gateway_masked(conn):
    rows = [
        Transaction(
            txn_date=date(2026, 11, 3),
            narration="UPI/DR/1/ravi@okaxis",
            direction=Direction.DEBIT,
            amount_paise=50_000,
            balance_paise=950_000,
        )
    ]
    save_statement(
        conn,
        "test-a",
        "g" * 64,
        StatementResult(status=Status.VERIFIED, transactions=rows, summary=StatementSummary()),
    )
    finance = build_finance_server(connect=lambda: nullcontext(conn))
    gateway = build_gateway({"finance": finance}, ALLOWED_TOOLS)

    async with Client(gateway) as client:
        result = await client.call_tool(
            "finance_get_transactions",
            {"account": "test-a", "start": "2026-11-01", "end": "2026-11-30"},
        )

    row = result.structured_content["transactions"][0]
    assert row["narration"] == "UPI/DR/1/ra***@okaxis"
    assert row["amount_rupees"] == "500.00"


async def test_cardbills_read_tools_only():
    assert {"cardbills_list_bills", "cardbills_list_unread"} <= ALLOWED_TOOLS
    async with Client(real_gateway) as client:
        names = {t.name for t in await client.list_tools()}
    assert {"cardbills_list_bills", "cardbills_list_unread"} <= names
    assert not any("sync" in name or "connect" in name for name in names)


INSIGHTS_TOOLS = {
    "insights_spending_this_month",
    "insights_monthly_summary",
    "insights_subscriptions",
    "insights_odd_charges",
    "insights_loans",
    "insights_emergency_cover",
    "insights_forecast",
    "insights_who_owes_me",
    "insights_missing_statements",
}


async def test_insights_tools_allowed():
    assert INSIGHTS_TOOLS <= ALLOWED_TOOLS
    assert len(ALLOWED_TOOLS) == 14
    async with Client(real_gateway) as client:
        names = {t.name for t in await client.list_tools()}
    assert INSIGHTS_TOOLS <= names
