"""What routes receive through FastAPI's Depends."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from datetime import date
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request
from fastmcp import FastMCP
from langchain_core.language_models import BaseChatModel
from sqlalchemy import Connection

from paisa_pilot.cardbills.mailbox import ListMailbox, Mailbox, NotConnected, gmail_mailbox
from paisa_pilot.categoriser import Classify
from paisa_pilot.config import get_settings
from paisa_pilot.db import get_engine
from paisa_pilot.demo.emails import bill_emails
from paisa_pilot.demo.priya import generate
from paisa_pilot.insights.paragraph import Writer, openai_writer
from paisa_pilot.insights.reports import coverage_now, latest_dates
from paisa_pilot.llm_classifier import MissingSettings, openai_classifier
from paisa_pilot.storage.tokens import MissingKey, get_cipher

if TYPE_CHECKING:  # boto3 and Langfuse load only when the chat first needs them
    from paisa_pilot.guardrails.check import Guard
    from paisa_pilot.tracing import Tracer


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


MODEL_TIMEOUT_SECONDS = 30


def get_chat_model() -> BaseChatModel | None:
    """The OpenAI chat model, or None when OPENAI_API_KEY or OPENAI_MODEL is not set."""
    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_model:
        return None
    from langchain_openai import ChatOpenAI  # imported here: the API starts without it

    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        timeout=MODEL_TIMEOUT_SECONDS,
    )


ChatModelDep = Annotated[BaseChatModel | None, Depends(get_chat_model)]


def get_gateway() -> FastMCP:
    """The one MCP gateway: allowlist, audit and masking around every tool the chat uses."""
    from paisa_pilot.mcp.gateway import gateway

    return gateway


GatewayDep = Annotated[FastMCP, Depends(get_gateway)]


UsageTx = Callable[[], AbstractContextManager[Connection]]


def get_usage_tx() -> UsageTx:
    """Short transactions of their own for the chat's daily-cap bookkeeping, committed at
    once, so a question in flight never holds the day's row locked."""
    return lambda: get_engine().begin()


UsageTxDep = Annotated[UsageTx, Depends(get_usage_tx)]


def get_guard_dep() -> "Guard | None":
    """The Bedrock guardrail, or None when it is not set up."""
    from paisa_pilot.guardrails.check import get_guard

    return get_guard()


GuardDep = Annotated["Guard | None", Depends(get_guard_dep)]


def get_tracer_dep() -> "Tracer":
    """Langfuse tracing for the owner, or a tracer that does nothing."""
    from paisa_pilot.tracing import get_tracer

    return get_tracer()


TracerDep = Annotated["Tracer", Depends(get_tracer_dep)]
