"""MCP server giving agents read-only access to the user's stored transactions."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import BaseModel
from sqlalchemy import Connection

from mcp.types import ToolAnnotations
from paisa_pilot.db import get_engine
from paisa_pilot.storage import queries

MAX_ROWS = 500  # keeps one tool answer small enough for a model's context

Connect = Callable[[], AbstractContextManager[Connection]]
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)


class Account(BaseModel):
    account: str
    transactions: int
    first_date: date
    last_date: date
    latest_balance_rupees: str | None


class TransactionRow(BaseModel):
    date: date
    direction: str
    amount_rupees: str
    balance_rupees: str | None
    narration: str


class TransactionPage(BaseModel):
    account: str
    transactions: list[TransactionRow]
    truncated: bool  # more rows exist; ask for a shorter date range


def rupees(paise: int | None) -> str | None:
    """Rupees as exact text, like '1234.50'.

    Models read rupees more reliably than paise, and text keeps the value exact where a
    float could not (0.1 + 0.2 is not 0.3 in floating point).
    """
    if paise is None:
        return None
    sign = "-" if paise < 0 else ""
    whole, part = divmod(abs(paise), 100)
    return f"{sign}{whole}.{part:02d}"


def _connect() -> AbstractContextManager[Connection]:
    return get_engine().connect()


def build_finance_server(connect: Connect = _connect) -> FastMCP:
    """The server, with the database connection passed in so tests can supply their own."""
    server = FastMCP(
        "finance",
        instructions=(
            "Read-only access to the user's verified bank transactions. "
            "Amounts are in Indian rupees. Call list_accounts first to see the account labels."
        ),
    )

    @server.tool(annotations=READ_ONLY)
    def list_accounts() -> list[Account]:
        """The user's bank accounts: transaction count, date range and latest balance."""
        with connect() as conn:
            return [
                Account(
                    account=a.account,
                    transactions=a.transactions,
                    first_date=a.first_date,
                    last_date=a.last_date,
                    latest_balance_rupees=rupees(a.latest_balance_paise),
                )
                for a in queries.list_accounts(conn)
            ]

    @server.tool(annotations=READ_ONLY)
    def get_transactions(account: str, start: date, end: date) -> TransactionPage:
        """Transactions for one account between two dates (inclusive), oldest first.

        Use an account label from list_accounts. At most 500 rows are returned; if
        `truncated` is true, ask again with a shorter date range.
        """
        if start > end:
            raise ToolError("start must be on or before end")
        with connect() as conn:
            rows = queries.get_transactions(conn, account, start, end, limit=MAX_ROWS + 1)
        return TransactionPage(
            account=account,
            transactions=[
                TransactionRow(
                    date=r.txn_date,
                    direction=r.direction,
                    amount_rupees=rupees(r.amount_paise),
                    balance_rupees=rupees(r.balance_paise),
                    narration=r.narration,
                )
                for r in rows[:MAX_ROWS]
            ],
            truncated=len(rows) > MAX_ROWS,
        )

    return server


server = build_finance_server()
