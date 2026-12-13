import re
from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from sqlalchemy import Connection

from paisa_pilot.db import get_engine
from paisa_pilot.insights.reports import (
    coverage_now,
    emergency_now,
    forecast_now,
    ious_now,
    loans_now,
    odd_charges_now,
    recurring_now,
    spending_now,
    summary_of,
)
from paisa_pilot.jsonable import as_json
from paisa_pilot.mcp.finance_server import READ_ONLY

Connect = Callable[[], AbstractContextManager[Connection]]
NO_DATA = {"no_data": True}
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _connect() -> AbstractContextManager[Connection]:
    return get_engine().connect()


def build_insights_server(
    connect: Connect = _connect, today: Callable[[], date] = date.today
) -> FastMCP:
    server = FastMCP(
        "insights",
        instructions=(
            "Read-only insights computed from the user's bank statements. Amounts are exact "
            "rupee text. Every figure here is already worked out: quote it, never recompute."
        ),
    )

    @server.tool(annotations=READ_ONLY)
    def spending_this_month() -> dict[str, Any]:
        """This month's spending so far by category: spent, pace for the whole month, usual
        level (median of the last 3 full months), budget and budget left, up to data_to."""
        with connect() as conn:
            month = spending_now(conn, today())
        return NO_DATA if month is None else as_json(month)

    @server.tool(annotations=READ_ONLY)
    def monthly_summary(month: str) -> dict[str, Any]:
        """One month's figures (month as YYYY-MM): spending, income, savings rate, needs vs
        wants, recurring vs one-off, totals by category and merchant, biggest debits, small
        leaks."""
        match = MONTH.match(month)
        if match is None:
            raise ToolError("month must look like 2026-11")
        with connect() as conn:
            summary = summary_of(conn, date(int(match[1]), int(match[2]), 1), today())
        return NO_DATA if summary is None else as_json(summary)

    @server.tool(annotations=READ_ONLY)
    def subscriptions() -> dict[str, Any]:
        """Active subscriptions with their usual amount and next date, the monthly total, the
        number of price rises, and count = how many are active."""
        with connect() as conn:
            report = recurring_now(conn, today())
        if report is None:
            return NO_DATA
        return {**as_json(report.subscriptions), "count": len(report.subscriptions.active)}

    @server.tool(annotations=READ_ONLY)
    def odd_charges() -> dict[str, Any]:
        """Possible duplicate charges, new or higher bank fees, and unusually large payments
        from this month and last month; count = how many alerts."""
        with connect() as conn:
            alerts = odd_charges_now(conn, today())
        return {"alerts": as_json(alerts), "count": len(alerts)}

    @server.tool(annotations=READ_ONLY)
    def loans() -> dict[str, Any]:
        """Confirmed loans with EMI, outstanding, interest left and payoff date, plus EMIs
        found in the statements but not yet confirmed; count = confirmed loans."""
        with connect() as conn:
            report = loans_now(conn, today())
        return {**as_json(report), "count": len(report.loans)}

    @server.tool(annotations=READ_ONLY)
    def emergency_cover() -> dict[str, Any]:
        """Months of essential spending the liquid balances would cover, against the target."""
        with connect() as conn:
            cover = emergency_now(conn, today())
        return NO_DATA if cover is None else as_json(cover)

    @server.tool(annotations=READ_ONLY)
    def forecast() -> dict[str, Any]:
        """Money expected to be left at the next salary: liquid balance minus recurring
        payments and unpaid card bills due before then, each listed."""
        with connect() as conn:
            result = forecast_now(conn, today())
        return NO_DATA if result is None else as_json(result)

    @server.tool(annotations=READ_ONLY)
    def who_owes_me() -> dict[str, Any]:
        """Money the user lent or split, repayments, and what is still owed; count = how many
        still have money owed."""
        with connect() as conn:
            report = ious_now(conn, today())
        owing = sum(1 for status in report.ious if status.outstanding_paise > 0)
        return {**as_json(report), "count": owing}

    @server.tool(annotations=READ_ONLY)
    def missing_statements() -> dict[str, Any]:
        """Per account: the days covered by statements, gaps between statements, and whether
        the data is stale; count = accounts with a gap or stale data."""
        with connect() as conn:
            coverage = coverage_now(conn, today())
        problems = sum(1 for c in coverage if c.gaps or c.stale)
        return {"accounts": as_json(coverage), "count": problems}

    return server


server = build_insights_server()
