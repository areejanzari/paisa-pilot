from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from paisa_pilot.insights import paragraph
from paisa_pilot.insights.coverage import check_coverage
from paisa_pilot.insights.paragraph import (
    Paragraph,
    facts_text,
    numbers_in,
    unchecked_numbers,
    write_paragraph,
)
from paisa_pilot.insights.summary import monthly_summary
from paisa_pilot.llm_classifier import MissingSettings
from paisa_pilot.storage.preferences import UserSettings

NOV = date(2026, 11, 1)


@pytest.fixture
def summary(txn):
    rows = [
        txn(date(2026, 11, 3), 85_000, "salary", direction="credit"),
        txn(date(2026, 11, 5), 22_000, "rent", narration="UPI/DR/1/SHARMA RENTALS"),
        txn(date(2026, 11, 9), 1_234.50, "food", narration="UPI/DR/2/SWIGGY"),
        txn(date(2026, 11, 30), 99.49, None),
    ]
    return monthly_summary(rows, NOV, [], UserSettings(), {})


def test_numbers_in():
    # A number glued to letters ('x2', 'Rs.850') is still a number and still checked.
    text = "₹1,20,000 and 38.5% in 2026, 3 times. Also x2, 4th and Rs.850."
    assert numbers_in(text) == {
        Decimal("120000"),
        Decimal("38.5"),
        Decimal("2026"),
        Decimal("3"),
        Decimal("2"),
        Decimal("4"),
        Decimal("850"),
    }


def test_facts_round_to_whole_rupees(summary):
    facts = facts_text(summary)
    assert "November 2026" in facts
    assert "1235" in facts.replace(",", "")  # ₹1,234.50 rounds half up
    assert "99" in facts.replace(",", "")  # ₹99.49 rounds down
    assert "1234.5" not in facts


def test_facts_have_no_merchants_or_narrations(priya):
    end = date(2026, 12, 20)
    txns, periods, settings, budgets = priya(end)
    s = monthly_summary(txns, NOV, check_coverage(periods, end, 10), settings, budgets)
    facts = facts_text(s).upper()
    for word in ["SWIGGY", "UPI", "ANKIT", "SHARMA", "NEFT", "ACME"]:
        assert word not in facts
    assert "FOOD" in facts


def test_unchecked_numbers(summary):
    facts = facts_text(summary)
    assert unchecked_numbers("You spent ₹22,000 on rent in November 2026.", facts) == set()
    assert unchecked_numbers("About 42k went out.", facts) == {Decimal("42")}


def first_number(facts: str) -> str:
    return str(sorted(numbers_in(facts))[-1])


def test_good_paragraph_checked_first_time(summary):
    notes = []

    def writer(facts, note):
        notes.append(note)
        return f"Rent was ₹{first_number(facts)}."

    assert write_paragraph(summary, writer) == Paragraph(
        f"Rent was ₹{first_number(facts_text(summary))}.", "checked", 1
    )
    assert notes == [None]


def test_bad_number_retried_with_note_then_checked(summary):
    notes = []

    def writer(facts, note):
        notes.append(note)
        return "You spent 42k." if note is None else f"You spent {first_number(facts)}."

    p = write_paragraph(summary, writer)
    assert (p.status, p.attempts) == ("checked", 2)
    assert "42" in notes[1]


def test_still_bad_after_retry_is_dropped(summary):
    p = write_paragraph(summary, lambda facts, note: "Roughly ₹1 lakh, or 100000.")
    assert p == Paragraph(None, "dropped", 2)


def test_blank_reply_is_not_a_paragraph(summary):
    replies = iter(["   ", "In November 2026 rent took the most."])
    p = write_paragraph(summary, lambda facts, note: next(replies))
    assert p == Paragraph("In November 2026 rent took the most.", "checked", 2)


def test_month_year_is_allowed(summary):
    p = write_paragraph(summary, lambda facts, note: "In November 2026 rent took the most.")
    assert p.status == "checked"


def test_openai_writer_needs_settings(monkeypatch):
    monkeypatch.setattr(
        paragraph, "get_settings", lambda: SimpleNamespace(openai_api_key=None, openai_model=None)
    )
    with pytest.raises(MissingSettings):
        paragraph.openai_writer()


@pytest.mark.parametrize(
    "reply",
    [
        "You spent about twelve thousand rupees on food.",
        "Roughly one lakh went out this year.",
        "Food came to 3k this month.",
        "Rent was 2 crores.",
    ],
)
def test_amounts_in_words_fail_the_check(summary, reply):
    assert write_paragraph(summary, lambda facts, note: reply) == Paragraph(None, "dropped", 2)


def test_instructions_forbid_any_advice():
    assert "do not give any advice" in paragraph.INSTRUCTIONS.lower()


def test_facts_name_recurring_and_one_off(summary):
    facts = facts_text(summary)
    assert "Recurring payments: ₹" in facts and "One-off spending: ₹" in facts
