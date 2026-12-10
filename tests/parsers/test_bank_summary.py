from datetime import date

import pytest

from paisa_pilot.parsers.bank.layout import Line, Word
from paisa_pilot.parsers.bank.summary import LABELS, _value_below, read_period, read_summary


def line(top: float, *texts: str, x: float = 40, step: float = 70, page: int = 0) -> Line:
    """A line of words spaced evenly from `x`, like a simple summary row."""
    words = [
        Word(t, x + step * i, x + step * i + 5 * len(t), top, page) for i, t in enumerate(texts)
    ]
    return Line(page=page, top=top, words=words)


def test_reads_labels_with_values_on_the_same_line():
    lines = [
        line(50, "Opening", "Balance", ":", "10,000.00"),
        line(70, "Closing", "Balance:", "9,500.00", "Cr"),
        line(90, "Total", "Debits", "1,500.00", "Total", "Credits", "1,000.00"),
    ]

    summary = read_summary(lines, []).summary

    assert summary.opening_balance_paise == 1_000_000
    assert summary.closing_balance_paise == 950_000
    assert summary.total_withdrawals_paise == 150_000
    assert summary.total_deposits_paise == 100_000


def test_reads_a_header_row_with_values_underneath():
    header = line(50, "Opening", "Balance", "Dr", "Count", "Debits", "Credits", step=60)
    values = Line(
        0,
        62,
        [
            Word("10,000.00", 60, 105, 62, 0),  # under "Opening Balance"
            Word("3", 225, 230, 62, 0),  # under "Dr Count"
            Word("1,500.00", 285, 325, 62, 0),  # under "Debits"
            Word("1,000.00", 345, 385, 62, 0),  # under "Credits"
        ],
    )

    summary = read_summary([header, values], []).summary

    assert summary.opening_balance_paise == 1_000_000
    assert summary.withdrawal_count == 3
    assert summary.total_withdrawals_paise == 150_000
    assert summary.total_deposits_paise == 100_000


def test_overdrawn_closing_balance_is_negative():
    summary = read_summary([line(50, "Closing", "Balance", "500.00 Dr")], []).summary

    assert summary.closing_balance_paise == -50_000


def test_table_header_over_a_transaction_row_is_not_a_summary():
    header = line(50, "Date", "Narration", "Withdrawals", "Deposits", "Balance")
    first_txn = line(62, "01-12-2026", "UPI", "500.00", "", "9,500.00")

    summary = read_summary([header, first_txn], [first_txn]).summary

    assert summary.total_withdrawals_paise is None
    assert summary.total_deposits_paise is None


def test_two_different_values_for_one_field_are_a_conflict_not_a_guess():
    lines = [
        line(50, "Opening", "Balance", "10,000.00"),
        line(400, "Opening", "Balance", "9,000.00"),
    ]

    read = read_summary(lines, [])

    assert read.summary.opening_balance_paise is None
    assert read.conflicts == ["opening_balance_paise"]


def test_the_same_value_printed_twice_is_fine():
    lines = [
        line(50, "Closing", "Balance", "9,500.00"),
        line(400, "Closing", "Balance", "9,500.00"),
    ]

    read = read_summary(lines, [])

    assert read.summary.closing_balance_paise == 950_000
    assert read.conflicts == []


def test_missing_fields_stay_empty():
    summary = read_summary([line(50, "Account", "Statement")], []).summary

    assert summary.opening_balance_paise is None
    assert summary.withdrawal_count is None


def period_of(*texts: str):
    return read_period([line(50, *texts)]).period


def test_reads_the_statement_period_in_common_forms():
    november = (date(2026, 11, 1), date(2026, 11, 30))

    assert period_of("Period", ":", "01-Nov-2026", "to", "30-Nov-2026") == november
    assert period_of("From", "01/11/2026", "To", "30/11/2026") == november
    assert period_of("01", "Nov", "2026", "to", "30", "Nov", "2026") == november


def test_a_backwards_range_or_plain_text_is_not_a_period():
    assert period_of("30-Nov-2026", "to", "01-Nov-2026") is None
    assert period_of("Transfer", "to", "savings") is None


def test_the_same_period_on_every_page_is_fine():
    lines = [line(50, "01-Nov-2026", "to", "30-Nov-2026", page=p) for p in range(3)]

    read = read_period(lines)

    assert read.period == (date(2026, 11, 1), date(2026, 11, 30))


def test_two_different_periods_are_reported_not_guessed():
    lines = [
        line(50, "Statement", "period", "01-Nov-2026", "to", "30-Nov-2026"),
        line(400, "Interest", "from", "01-Oct-2026", "to", "31-Oct-2026"),
    ]

    read = read_period(lines)

    assert read.period is None
    assert len(read.candidates) == 2


def test_a_value_below_an_unrelated_line_is_still_found():
    header = line(50, "Opening", "Balance")
    note = line(62, "(as", "per", "bank", "records)", x=300)  # nothing under the label
    values = Line(0, 74, [Word("10,000.00", 40, 85, 74, 0)])

    summary = read_summary([header, note, values], []).summary

    assert summary.opening_balance_paise == 1_000_000


def test_value_below_refuses_lines_too_far_down_on_its_own():
    header = line(50, "Opening", "Balance")
    far = Line(0, 200, [Word("10,000.00", 40, 85, 200, 0)])

    assert _value_below("opening_balance_paise", 70, header, [far], 30, 40) is None


def test_a_value_is_never_taken_from_the_transaction_table():
    header = line(50, "Opening", "Balance")
    first_txn = Line(0, 62, [Word("01-12-2026", 40, 90, 62, 0), Word("500.00", 60, 90, 62, 0)])

    summary = read_summary([header, first_txn], [first_txn]).summary

    assert summary.opening_balance_paise is None


def test_no_two_labels_of_equal_length_can_claim_the_same_words():
    # Longer labels win by design. Equal-length labels that overlap (one ending in the
    # words the other starts with) would make the result depend on list order.
    labels = [(name, label.split()) for name, group in LABELS.items() for label in group]
    for name_a, a in labels:
        for name_b, b in labels:
            if (name_a, a) == (name_b, b) or len(a) != len(b):
                continue
            overlaps = [k for k in range(1, len(a) + 1) if a[-k:] == b[:k]]
            assert not overlaps, f"{a} ({name_a}) and {b} ({name_b}) can overlap"


def two_line_header_summary(value_gap: float) -> list[Line]:
    """A summary whose labels are split over two lines, with values below them.

    Invented layout: six columns, each label centred over its value. `value_gap` is
    the distance from the lower label line down to the value line.
    """
    upper_top, lower_top = 100.0, 110.0
    columns = [
        ("OPENING", "BALANCE", "10,000.00"),
        ("TOTAL", "WITHDRAWALS", "1,700.00"),
        ("TOTAL", "DEPOSITS", "1,000.00"),
        ("NO.OF", "WITHDRAWALS", "3"),
        ("NO.OF", "DEPOSITS", "1"),
        ("CLOSING", "BALANCE", "9,300.00"),
    ]

    def centred(text: str, centre: float, top: float) -> Word:
        half = 2.5 * len(text)
        return Word(text, centre - half, centre + half, top, 0)

    centres = [80 + 90 * i for i in range(len(columns))]
    rows = [(upper_top, 0), (lower_top, 1), (lower_top + value_gap, 2)]
    return [
        Line(0, top, [centred(col[part], c, top) for col, c in zip(columns, centres, strict=True)])
        for top, part in rows
    ]


@pytest.mark.parametrize("value_gap", [12.0, 20.0, 28.0])
def test_reads_a_summary_whose_labels_are_split_over_two_lines(value_gap):
    read = read_summary(two_line_header_summary(value_gap), [])

    assert read.conflicts == []
    assert read.summary.opening_balance_paise == 1_000_000
    assert read.summary.total_withdrawals_paise == 170_000
    assert read.summary.total_deposits_paise == 100_000
    assert read.summary.withdrawal_count == 3
    assert read.summary.deposit_count == 1
    assert read.summary.closing_balance_paise == 930_000


def test_values_too_far_below_a_two_line_header_are_not_used():
    read = read_summary(two_line_header_summary(value_gap=60.0), [])

    assert read.summary.opening_balance_paise is None


def test_a_two_line_table_header_adds_nothing_and_conflicts_with_nothing():
    upper = line(384, "TRANSACTION", "VALUE", "NARRATION", "WITHDRAWALS", "DEPOSITS", "CLOSING")
    lower = line(394, "DATE", "DATE", "", "", "", "BALANCE")
    lower.words = [w for w in lower.words if w.text]
    first_txn = line(410, "01-12-2026", "01-12-2026", "UPI", "500.00", "", "9,500.00")

    read = read_summary([*two_line_header_summary(20.0), upper, lower, first_txn], [first_txn])

    assert read.conflicts == []
    assert read.summary.closing_balance_paise == 930_000


def test_a_line_above_a_table_header_is_not_stacked_into_it():
    # 'Opening Balance' sits right above the table header. Stacking the two would turn
    # 'Withdrawals' and 'Deposits' into labels and lose the opening balance.
    opening = line(50, "Opening", "Balance", "10,000.00", step=50)
    header = line(64, "Date", "Value", "Narration", "Withdrawals", "Deposits", "Balance")

    read = read_summary([opening, header], [])

    assert read.summary.opening_balance_paise == 1_000_000
