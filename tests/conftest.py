"""Fixtures shared by every test folder."""

from collections.abc import Callable
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas

from paisa_pilot import tracing
from paisa_pilot.db import database_is_up, get_engine
from paisa_pilot.guardrails import check

PAGE_HEIGHT = 842  # A4 in points; reportlab measures y from the bottom


def draw_statement(path: Path, password: str | None = None) -> None:
    """An invented statement drawn as a real PDF, with right-aligned amounts."""
    pdf = canvas.Canvas(str(path), pagesize=(595, PAGE_HEIGHT), encrypt=password)
    pdf.setFont("Helvetica", 9)
    y = PAGE_HEIGHT - 60

    def text(x: float, s: str) -> None:
        pdf.drawString(x, y, s)

    def right(x: float, s: str) -> None:
        pdf.drawRightString(x, y, s)

    text(40, "Statement period 01-Nov-2026 to 30-Nov-2026")
    y -= 14
    text(40, "Opening Balance")
    right(200, "10,000.00")
    y -= 20
    for day, narration, withdrawal, deposit, balance in [
        ("03-11-2026", "UPI/DR/1/SHOP", "500.00", "", "9,500.00"),
        ("10-11-2026", "NEFT SALARY", "", "1,000.00", "10,500.00"),
        ("15-11-2026", "UPI/DR/2/GROCER", "1,000.00", "", "9,500.00"),
        ("20-11-2026", "ATM WDL", "200.00", "", "9,300.00"),
    ]:
        text(40, day)
        text(100, day)
        text(160, narration)
        if withdrawal:
            right(400, withdrawal)
        if deposit:
            right(470, deposit)
        right(550, balance)
        y -= 14
    y -= 6
    text(40, "Closing Balance")
    right(200, "9,300.00")
    pdf.save()


@pytest.fixture(autouse=True)
def no_real_langfuse_or_aws(monkeypatch):
    """No test sends traces to the real Langfuse or asks the real AWS guardrail."""
    monkeypatch.setattr(tracing, "tracer_from_settings", lambda settings: tracing.NO_TRACER)
    monkeypatch.setattr(check, "guard_from_settings", lambda settings: None)
    tracing.get_tracer.cache_clear()
    check.get_guard.cache_clear()
    yield
    tracing.get_tracer.cache_clear()
    check.get_guard.cache_clear()


@pytest.fixture
def statement_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Make an invented statement PDF: statement_pdf(), or statement_pdf(password="x")."""

    def make(name: str = "statement.pdf", password: str | None = None) -> Path:
        path = tmp_path / name
        draw_statement(path, password)
        return path

    return make


@pytest.fixture
def conn():
    """A database connection whose changes are rolled back after each test.

    Tests run against your local Postgres (docker compose up -d db, alembic upgrade head)
    and leave no data behind.
    """
    engine = get_engine()
    if not database_is_up(engine):
        pytest.skip("Postgres is not running: docker compose up -d db")
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
