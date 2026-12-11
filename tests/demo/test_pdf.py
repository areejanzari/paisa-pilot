import io
from dataclasses import replace
from datetime import date, timedelta

import pdfplumber
import pytest

from paisa_pilot.demo.pdf import render_statement
from paisa_pilot.demo.priya import generate
from paisa_pilot.parsers.bank.models import Direction
from paisa_pilot.parsers.bank.reader import read_words
from paisa_pilot.parsers.bank.statement import Status, parse_statement


def rows(transactions):
    return [
        (t.txn_date, t.narration, t.direction, t.amount_paise, t.balance_paise)
        for t in transactions
    ]


def pages(pdf: bytes) -> int:
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        return len(document.pages)


@pytest.fixture(scope="module")
def data():
    return generate(date(2026, 12, 20))


def test_renders_a_pdf(data):
    assert render_statement(data.statements[0]).startswith(b"%PDF-")


def test_same_statement_gives_identical_bytes(data):
    assert render_statement(data.statements[3]) == render_statement(data.statements[3])


def test_parser_verifies_every_statement_exactly(data):
    """The golden test: the real parser reads back exactly what the generator made."""
    for st in data.statements:
        result = parse_statement(read_words(render_statement(st)))

        assert result.status is Status.VERIFIED, (st.period_start, result.checks)
        assert result.period == (st.period_start, st.period_end)
        assert rows(result.transactions) == rows(st.transactions)
        assert all(t.value_date == t.txn_date for t in result.transactions)


@pytest.mark.parametrize("end", [date(2026, 12, 1), date(2026, 12, 31), date(2028, 3, 15)])
def test_parser_verifies_edge_end_dates(end):
    statements = generate(end).statements
    for st in (statements[0], statements[-1]):
        result = parse_statement(read_words(render_statement(st)))

        assert result.status is Status.VERIFIED, (st.period_start, result.checks)
        assert rows(result.transactions) == rows(st.transactions)


def test_a_long_month_spans_pages(data):
    st = data.statements[5]
    balance = st.opening_balance_paise
    many = []
    for i in range(90):
        balance -= 10_000
        many.append(
            replace(
                st.transactions[0],
                txn_date=st.period_start + timedelta(days=i * 28 // 90),
                narration=f"UPI/DR/{100_000_000_000 + i}/SHOP",
                direction=Direction.DEBIT,
                amount_paise=10_000,
                balance_paise=balance,
            )
        )
    long_month = replace(st, transactions=tuple(many), closing_balance_paise=balance)
    pdf = render_statement(long_month)
    result = parse_statement(read_words(pdf))

    assert pages(pdf) >= 2
    assert result.status is Status.VERIFIED, result.checks
    assert rows(result.transactions) == rows(long_month.transactions)
