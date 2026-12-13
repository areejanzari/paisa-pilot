"""What routes receive through FastAPI's Depends."""

from collections.abc import Callable, Iterator
from datetime import date
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Connection

from paisa_pilot.cardbills.mailbox import ListMailbox, Mailbox, NotConnected, gmail_mailbox
from paisa_pilot.categoriser import Classify
from paisa_pilot.db import get_engine
from paisa_pilot.demo.emails import bill_emails
from paisa_pilot.demo.priya import generate
from paisa_pilot.insights.paragraph import Writer, openai_writer
from paisa_pilot.insights.reports import coverage_now, latest_dates
from paisa_pilot.llm_classifier import MissingSettings, openai_classifier
from paisa_pilot.storage.tokens import MissingKey, get_cipher


def get_conn() -> Iterator[Connection]:
    """One database transaction per request: saved if the route succeeds, undone if it fails."""
    with get_engine().begin() as conn:
        yield conn


# scope="function": the transaction is saved before the response goes out, so a reply
# never reports a save that then fails.
ConnDep = Annotated[Connection, Depends(get_conn, scope="function")]


def get_classifier() -> Classify | None:
    """The OpenAI classifier, or None when OPENAI_API_KEY or OPENAI_MODEL is not set."""
    try:
        return openai_classifier()
    except MissingSettings:
        return None


ClassifierDep = Annotated[Classify | None, Depends(get_classifier)]


def get_writer() -> Writer | None:
    """The OpenAI paragraph writer, or None when OPENAI_API_KEY or OPENAI_MODEL is not set."""
    try:
        return openai_writer()
    except MissingSettings:
        return None


WriterDep = Annotated[Writer | None, Depends(get_writer)]

OpenMailbox = Callable[[Connection], Mailbox]


def _gmail(conn: Connection) -> Mailbox:
    try:
        cipher = get_cipher()
    except MissingKey as error:  # without the key there is no stored grant to open
        raise NotConnected(str(error)) from error
    return gmail_mailbox(conn, cipher)


def _demo(conn: Connection) -> Mailbox:
    """Priya's own bill emails, rebuilt up to the last day of her data."""
    latest = latest_dates(conn, coverage_now(conn, date.today()))
    if not latest:
        return ListMailbox({})
    return ListMailbox(bill_emails(generate(max(latest.values()))))


def get_open_mailbox(request: Request) -> OpenMailbox:
    """Gmail in the real setup, Priya's emails in the demo."""
    return _demo if request.app.state.mode == "demo" else _gmail


MailboxDep = Annotated[OpenMailbox, Depends(get_open_mailbox)]
