from datetime import date

import pytest

from paisa_pilot.parsers.bank.layout import (
    Word,
    find_transaction_lines,
    group_lines,
    normalize_date_text,
    parse_date,
)


def w(text: str, x0: float, top: float, page: int = 0) -> Word:
    """Build a test word; width is roughly 5 points per character."""
    return Word(text=text, x0=x0, x1=x0 + 5 * len(text), top=top, page=page)


# --- date parsing -----------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("09 - Dec-2026", "09-Dec-2026"),
        ("09/12/ 2026", "09-12-2026"),
        ("09.12.2026", "09-12-2026"),
        ("01 Nov 2026", "01 Nov 2026"),
    ],
)
def test_normalize_date_text_removes_spacing_and_unifies_separators(text, expected):
    assert normalize_date_text(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("01-Nov-2026", date(2026, 11, 1)),
        ("05/11/2026", date(2026, 11, 5)),
        ("05/11/26", date(2026, 11, 5)),
        ("30-11-2026", date(2026, 11, 30)),
        ("09 - Dec-2026", date(2026, 12, 9)),
        ("09/12/ 2026", date(2026, 12, 9)),
        ("09.12.2026", date(2026, 12, 9)),
        ("09-December-2026", date(2026, 12, 9)),
        ("01 Nov 2026", date(2026, 11, 1)),
    ],
)
def test_parse_date_accepts_common_bank_formats(text, expected):
    assert parse_date(text) == expected


@pytest.mark.parametrize("text", ["TRANSACTION", "Total", "31-02-2026", "24,000.00", ""])
def test_parse_date_returns_none_for_non_dates(text):
    assert parse_date(text) is None


# --- grouping words into lines ---------------------------------------------


def test_words_at_nearly_the_same_height_form_one_line_in_reading_order():
    words = [w("24,000.00", 376, 414.6), w("01-Nov-2026", 39, 414.0), w("UPI/DR/1/X", 173, 413.8)]

    lines = group_lines(words)

    assert len(lines) == 1
    assert [word.text for word in lines[0].words] == ["01-Nov-2026", "UPI/DR/1/X", "24,000.00"]


def test_wrapped_narration_is_a_separate_line():
    words = [w("01-Nov-2026", 39, 414), w("UPI/DR/1/are", 173, 414), w("ej4ybl/Payment", 173, 423)]

    lines = group_lines(words)

    assert [line.text for line in lines] == ["01-Nov-2026 UPI/DR/1/are", "ej4ybl/Payment"]


def test_same_height_on_different_pages_stays_separate():
    words = [w("01-Nov-2026", 39, 100, page=0), w("02-Nov-2026", 39, 100, page=1)]

    assert len(group_lines(words)) == 2


# --- finding transaction rows ----------------------------------------------


def test_only_lines_with_a_date_in_the_date_column_are_transactions():
    lines = group_lines(
        [
            w("TRANSACTION", 32, 384),
            w("NARRATION", 173, 384),
            w("DATE", 52, 394),
            w("BALANCE", 516, 394),
            w("01-Nov-2026", 39, 414),
            w("UPI/DR/1/are", 173, 414),
            w("ej4ybl/Payment", 173, 423),
            w("02-Nov-2026", 39, 444),
            w("NEFT/SALARY", 173, 444),
            w("Total", 300, 600),
        ]
    )

    found = find_transaction_lines(lines)

    assert [line.words[0].text for line in found] == ["01-Nov-2026", "02-Nov-2026"]


def test_rows_starting_with_a_serial_number_are_found():
    lines = group_lines(
        [
            w("1", 20, 100),
            w("01/11/2026", 39, 100),
            w("UPI/DR/1", 173, 100),
            w("2", 20, 130),
            w("02/11/2026", 39, 130),
            w("ATM/WDL", 173, 130),
        ]
    )

    assert len(find_transaction_lines(lines)) == 2


def test_a_date_inside_a_wrapped_narration_is_not_a_new_transaction():
    lines = group_lines(
        [
            w("01-Nov-2026", 39, 100),
            w("EMI", 173, 100),
            w("FOR", 173, 109),
            w("05-Nov-2026", 200, 109),
            w("02-Nov-2026", 39, 130),
            w("UPI/DR/2", 173, 130),
        ]
    )

    found = find_transaction_lines(lines)

    assert [line.top for line in found] == [100, 130]


def test_date_split_across_words_is_found():
    lines = group_lines(
        [
            w("09", 39, 100),
            w("-", 52, 100),
            w("Dec-2026", 60, 100),
            w("UPI/DR/1", 173, 100),
            w("10", 39, 130),
            w("-", 52, 130),
            w("Dec-2026", 60, 130),
            w("NEFT/CR", 173, 130),
        ]
    )

    assert len(find_transaction_lines(lines)) == 2


def test_dates_outside_the_statement_period_are_ignored():
    lines = group_lines(
        [
            w("01/11/2026", 39, 100),
            w("UPI/DR/1", 173, 100),
            w("1/2/3", 39, 130),
            w("REF", 173, 130),
        ]
    )

    found = find_transaction_lines(lines, period=(date(2026, 11, 1), date(2026, 11, 30)))

    assert [line.words[0].text for line in found] == ["01/11/2026"]
