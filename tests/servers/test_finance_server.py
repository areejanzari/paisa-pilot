from contextlib import nullcontext
from datetime import date

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError
from sqlalchemy import update

from paisa_pilot.mcp.finance_server import build_finance_server, rupees
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.repository import save_statement
from paisa_pilot.storage.schema import transactions


@pytest.fixture
def anyio_backend():
    return "asyncio"


def stored(conn, account: str, *rows: Transaction) -> None:
    result = StatementResult(
        status=Status.VERIFIED, transactions=list(rows), summary=StatementSummary()
    )
    save_statement(conn, account, account.ljust(64, "0"), result)


def txn(
    day: int,
    paise: int,
    balance: int,
    direction=Direction.DEBIT,
    narration="UPI/SHOP",
    month: date = date(2026, 11, 1),
):
    return Transaction(
        txn_date=month.replace(day=day),
        narration=narration,
        direction=direction,
        amount_paise=paise,
        balance_paise=balance,
    )


@pytest.fixture
def client(conn):
    """An MCP client talking to the server in memory, over the test's rolled-back connection."""
    return Client(build_finance_server(connect=lambda: nullcontext(conn)))


def test_rupees_are_exact_text():
    assert rupees(123_450) == "1234.50"
    assert rupees(5) == "0.05"
    assert rupees(-50_000) == "-500.00"
    assert rupees(None) is None


@pytest.mark.anyio
async def test_tools_are_listed_and_marked_read_only():
    async with Client(build_finance_server()) as client:
        tools = {t.name: t for t in await client.list_tools()}

    assert set(tools) == {"list_accounts", "get_transactions", "totals_by_category"}
    assert all(t.annotations.read_only_hint for t in tools.values())


@pytest.mark.integration
@pytest.mark.anyio
async def test_list_accounts_shows_counts_dates_and_latest_balance(conn, client):
    stored(conn, "test-a", txn(3, 50_000, 950_000), txn(9, 20_000, 930_000))
    stored(conn, "test-b", txn(5, 10_000, 90_000))

    async with client:
        result = await client.call_tool("list_accounts", {})

    accounts = {a["account"]: a for a in result.structured_content["result"]}
    assert accounts["test-a"]["transactions"] == 2
    assert accounts["test-a"]["first_date"] == "2026-11-03"
    assert accounts["test-a"]["latest_balance_rupees"] == "9300.00"


@pytest.mark.integration
@pytest.mark.anyio
async def test_get_transactions_returns_rupees_within_the_dates(conn, client):
    stored(conn, "test-a", txn(3, 50_050, 949_950), txn(9, 20_000, 929_950), txn(25, 100, 929_850))

    async with client:
        result = await client.call_tool(
            "get_transactions", {"account": "test-a", "start": "2026-11-01", "end": "2026-11-10"}
        )

    page = result.structured_content
    assert [row["date"] for row in page["transactions"]] == ["2026-11-03", "2026-11-09"]
    assert page["transactions"][0]["amount_rupees"] == "500.50"
    assert page["transactions"][0]["category"] is None  # not categorised yet
    assert page["truncated"] is False


@pytest.mark.integration
@pytest.mark.anyio
async def test_a_backwards_date_range_is_a_clear_error(client):
    async with client:
        with pytest.raises(ToolError, match="start must be on or before end"):
            await client.call_tool(
                "get_transactions", {"account": "x", "start": "2026-11-30", "end": "2026-11-01"}
            )


def categorise(conn, account: str, narration: str, category: str) -> None:
    conn.execute(
        update(transactions)
        .where(transactions.c.account == account, transactions.c.narration == narration)
        .values(category=category, category_source="llm")
    )


@pytest.mark.integration
@pytest.mark.anyio
async def test_totals_by_category_adds_up_each_category_exactly(conn, client):
    stored(
        conn,
        "test-a",
        txn(3, 10_050, 989_950, narration="UPI/TEA"),
        txn(4, 20_025, 969_925, narration="UPI/TEA"),
        txn(5, 50_000, 919_925, narration="UPI/BOOKS"),
        txn(6, 100_000, 1_019_925, Direction.CREDIT, narration="NEFT/REFUND"),
        txn(7, 1_000, 1_018_925, narration="UPI/NEW"),  # not categorised
        txn(28, 99_999, 918_926, narration="UPI/TEA"),  # outside the dates asked for
    )
    categorise(conn, "test-a", "UPI/TEA", "food")
    categorise(conn, "test-a", "UPI/BOOKS", "education")
    categorise(conn, "test-a", "NEFT/REFUND", "refund")

    async with client:
        result = await client.call_tool(
            "totals_by_category",
            {"account": "test-a", "start": "2026-11-01", "end": "2026-11-10"},
        )

    totals = result.structured_content
    rows = {(r["category"], r["direction"]): r for r in totals["by_category"]}
    assert rows[("food", "debit")]["total_rupees"] == "300.75"  # 100.50 + 200.25, exact
    assert rows[("food", "debit")]["transactions"] == 2
    assert rows[("education", "debit")]["total_rupees"] == "500.00"
    assert rows[("refund", "credit")]["total_rupees"] == "1000.00"
    assert rows[("uncategorised", "debit")]["total_rupees"] == "10.00"
    assert totals["money_out_rupees"] == "810.75"
    assert totals["money_in_rupees"] == "1000.00"


@pytest.mark.integration
@pytest.mark.anyio
async def test_totals_without_an_account_include_every_account(conn, client):
    # A month long ago, so nothing else stored in the database falls in the range.
    old = date(2001, 1, 1)
    stored(conn, "test-a", txn(3, 10_000, 990_000, narration="UPI/TEA", month=old))
    stored(conn, "test-b", txn(4, 20_000, 980_000, narration="UPI/TEA", month=old))
    categorise(conn, "test-a", "UPI/TEA", "food")
    categorise(conn, "test-b", "UPI/TEA", "food")

    async with client:
        result = await client.call_tool(
            "totals_by_category", {"start": "2001-01-01", "end": "2001-01-31"}
        )

    totals = result.structured_content
    assert totals["account"] is None
    assert totals["by_category"] == [
        {"category": "food", "direction": "debit", "transactions": 2, "total_rupees": "300.00"}
    ]
