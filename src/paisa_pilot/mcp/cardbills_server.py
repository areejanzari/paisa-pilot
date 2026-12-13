from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import date

from fastmcp import FastMCP
from pydantic import BaseModel
from sqlalchemy import Connection

from paisa_pilot.db import get_engine
from paisa_pilot.insights.reports import bills_now
from paisa_pilot.mcp.finance_server import READ_ONLY, rupees

Connect = Callable[[], AbstractContextManager[Connection]]


class BillRow(BaseModel):
    card: str
    issuer: str
    last4: str
    due_date: date
    total_rupees: str
    minimum_rupees: str | None
    status: str  # due, past_due, paid_seen or nothing_due
    days_left: int  # negative once the due date has passed


class UnreadRow(BaseModel):
    sender: str
    received_on: date
    reason: str


def _connect() -> AbstractContextManager[Connection]:
    return get_engine().connect()


def build_cardbills_server(
    connect: Connect = _connect, today: Callable[[], date] = date.today
) -> FastMCP:
    server = FastMCP(
        "cardbills",
        instructions=(
            "Read-only view of the user's credit card bills, read from the card issuers' "
            "emails. Amounts are in Indian rupees. 'paid_seen' means a payment of at least "
            "the minimum shows in a bank statement."
        ),
    )

    @server.tool(annotations=READ_ONLY)
    def list_bills() -> list[BillRow]:
        """Card bills due in the last 60 days or later, oldest due date first."""
        with connect() as conn:
            report = bills_now(conn, today())
        return [
            BillRow(
                card=b.card,
                issuer=b.issuer,
                last4=b.last4,
                due_date=b.due_date,
                total_rupees=rupees(b.total_paise),
                minimum_rupees=rupees(b.minimum_paise),
                status=b.status,
                days_left=b.days_left,
            )
            for b in report.bills
        ]

    @server.tool(annotations=READ_ONLY)
    def list_unread() -> list[UnreadRow]:
        """Emails from the user's card senders that could not be read as a bill, and why."""
        with connect() as conn:
            report = bills_now(conn, today())
        return [
            UnreadRow(sender=u.sender, received_on=u.received_on, reason=u.reason)
            for u in report.unread
        ]

    return server


server = build_cardbills_server()
