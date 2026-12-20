"""MCP server giving agents read-only access to the user's stored transactions."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel
from sqlalchemy import Connection

from paisa_pilot.categoriser import Category
from paisa_pilot.db import get_engine
from paisa_pilot.storage import queries

CATEGORIES = sorted({c.value for c in Category} | {queries.UNCATEGORISED})
MAX_ROWS = 150  # about 70 tokens a row: a page stays well under one question's token limit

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
    category: str | None  # empty until the categoriser has run


class TransactionPage(BaseModel):
    account: str
    transactions: list[TransactionRow]
    truncated: bool  # more rows exist; ask for a shorter date range


class CategoryTotalRow(BaseModel):
    category: str
    direction: str  # debit is money out, credit is money in
    transactions: int
    total_rupees: str


class CategoryTotals(BaseModel):
    start: date
    end: date
    account: str | None  # None means every account
    money_out_rupees: str
    money_in_rupees: str
    by_category: list[CategoryTotalRow]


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
    def get_transactions(
        account: str,
        start: date,
        end: date,
        search: str | None = None,
        category: str | None = None,
    ) -> TransactionPage:
        """Transactions for one account between two dates (inclusive), oldest first.

        Use an account label from list_accounts. To find particular payments (a shop, a
        person, a fee, a charge), pass `search` with a word from the description, or
        `category`, instead of listing every row. At most 150 rows are returned; if
        `truncated` is true, narrow the dates or add `search`.
        """
        if start > end:
            raise ToolError("start must be on or before end")
        if category is not None:
            category = category.strip().lower()
            if category not in CATEGORIES:
                raise ToolError(f"unknown category {category}; use one of {', '.join(CATEGORIES)}")
        with connect() as conn:
            rows = queries.get_transactions(
                conn, account, start, end, limit=MAX_ROWS + 1, search=search, category=category
            )
        return TransactionPage(
            account=account,
            transactions=[
                TransactionRow(
                    date=r.txn_date,
                    direction=r.direction,
                    amount_rupees=rupees(r.amount_paise),
                    balance_rupees=rupees(r.balance_paise),
                    narration=r.narration,
                    category=r.category,
                )
                for r in rows[:MAX_ROWS]
            ],
            truncated=len(rows) > MAX_ROWS,
        )

    @server.tool(annotations=READ_ONLY)
    def totals_by_category(start: date, end: date, account: str | None = None) -> CategoryTotals:
        """Money in and out per category between two dates (inclusive), added up exactly.

        Use this for questions like 'how much did I spend on food in November' instead of
        adding up transactions yourself. Leave out `account` to include every account.
        'debit' is money out and 'credit' is money in. 'uncategorised' rows have not been
        categorised yet; 'person_transfer' is money to or from individuals.
        """
        if start > end:
            raise ToolError("start must be on or before end")
        with connect() as conn:
            totals = queries.totals_by_category(conn, start, end, account)
        out = sum(t.total_paise for t in totals if t.direction == "debit")
        came_in = sum(t.total_paise for t in totals if t.direction == "credit")
        return CategoryTotals(
            start=start,
            end=end,
            account=account,
            money_out_rupees=rupees(out),
            money_in_rupees=rupees(came_in),
            by_category=[
                CategoryTotalRow(
                    category=t.category,
                    direction=t.direction,
                    transactions=t.transactions,
                    total_rupees=rupees(t.total_paise),
                )
                for t in totals
            ],
        )

    return server


server = build_finance_server()
