"""What routes receive through FastAPI's Depends."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Connection

from paisa_pilot.categoriser import Classify
from paisa_pilot.db import get_engine
from paisa_pilot.insights.paragraph import Writer, openai_writer
from paisa_pilot.llm_classifier import MissingSettings, openai_classifier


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
