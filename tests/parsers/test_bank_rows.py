from datetime import date

from paisa_pilot.parsers.bank.columns import Column, ColumnKind
from paisa_pilot.parsers.bank.layout import Line, Word
from paisa_pilot.parsers.bank.models import Direction
from paisa_pilot.parsers.bank.roles import Roles
from paisa_pilot.parsers.bank.rows import (
    build_transactions,
    collect_narrations,
    leading_date,
    merge_markers,
    split_line,
)

# Invented layout: txn date at 39, value date at 110, narration from 173,
# then amounts right-aligned at 410 (withdrawal), 480 (deposit) and 552 (balance).
COLUMNS = [
    Column(ColumnKind.DATE, 39, 39, 3),
    Column(ColumnKind.DATE, 110, 110, 3),
    Column(ColumnKind.AMOUNT, 410, 410, 3),
    Column(ColumnKind.AMOUNT, 480, 480, 3),
    Column(ColumnKind.AMOUNT, 552, 552, 3),
]
TWO_COLUMNS = Roles(balance=4, withdrawal=2, deposit=3)


def w(text: str, x0: float, top: float, x1: float | None = None) -> Word:
    return Word(text, x0, x0 + 5 * len(text) if x1 is None else x1, top, 0)


def right(text: str, edge: float, top: float) -> Word:
    """A right-aligned amount ending exactly at `edge`."""
    return Word(text, edge - 5 * len(text), edge, top, 0)


def txn(top: float, narration: str, withdrawal: str, deposit: str, balance: str) -> Line:
    words = [w("01-12-2026", 39, top), w("02-12-2026", 110, top)]
    words += [w(part, 173 + 60 * i, top) for i, part in enumerate(narration.split())]
    for text, edge in ((withdrawal, 410), (deposit, 480), (balance, 552)):
        if text:
            words.append(right(text, edge, top))
    return Line(page=0, top=top, words=words)


def test_merge_markers_joins_a_separate_dr_onto_its_amount():
    line = Line(0, 100, [w("UPI", 173, 100), w("DR", 200, 100), right("500.00", 552, 100)])
    line.words.append(w("Dr", 555, 100))

    merged = merge_markers(line)

    assert [x.text for x in merged.words] == ["UPI", "DR", "500.00 Dr"]
    assert merged.words[-1].x1 == 552  # keeps the number's edge, so alignment holds


def test_leading_date_reads_split_dates_and_skips_a_serial_number():
    words = [w("7", 10, 100), w("09", 39, 100), w("Dec", 55, 100), w("2026", 75, 100)]

    assert leading_date(words) == (date(2026, 12, 9), 4)


def test_split_line_finds_both_dates_and_drops_amounts_from_narration():
    parts = split_line(txn(100, "UPI/DR/1 SHOP", "500.00", "", "9,500.00"), COLUMNS)

    assert parts.txn_date == date(2026, 12, 1)
    assert parts.value_date == date(2026, 12, 2)
    assert [x.text for x in parts.narration] == ["UPI/DR/1", "SHOP"]


def test_value_date_column_further_along_the_line_is_found():
    # Some banks print the value date after the narration, in its own column.
    columns = [COLUMNS[0], Column(ColumnKind.DATE, 300, 300, 3), *COLUMNS[2:]]
    line = Line(0, 100, [w("01-12-2026", 39, 100), w("RENT", 173, 100), w("03-12-2026", 300, 100)])

    parts = split_line(line, columns)

    assert parts.value_date == date(2026, 12, 3)
    assert [x.text for x in parts.narration] == ["RENT"]


def test_wrapped_narration_cut_mid_word_joins_without_a_space():
    first = txn(100, "UPI/DR/123/name@okax", "500.00", "", "9,500.00")
    first.words[2] = w("UPI/DR/123/name@okax", 173, 100, x1=300)  # runs to the right edge
    wrap = Line(0, 110, [w("is", 173, 110)])

    narrations = collect_narrations([first, wrap], [first], COLUMNS)

    assert narrations == ["UPI/DR/123/name@okaxis"]


def test_wrapped_narration_ending_short_joins_with_a_space():
    first = txn(100, "PAYMENT TO", "500.00", "", "9,500.00")
    other = txn(130, "LONGER NARRATION EDGE", "10.00", "", "9,490.00")
    wrap = Line(0, 110, [w("AMAZON", 173, 110)])

    narrations = collect_narrations([first, wrap, other], [first, other], COLUMNS)

    assert narrations[0] == "PAYMENT TO AMAZON"


def test_a_far_or_amount_bearing_line_is_not_narration():
    first = txn(100, "SALARY", "", "50,000.00", "60,000.00")
    footer = Line(0, 200, [w("Page", 173, 200), w("1", 200, 200)])  # too far below
    total = Line(0, 110, [w("Total", 173, 110), right("50,000.00", 480, 110)])  # has an amount

    assert collect_narrations([first, total, footer], [first], COLUMNS) == ["SALARY"]


def test_narration_starting_above_the_date_line_belongs_to_the_row_below():
    # Invented layout: each narration is two lines and the date is level with the second,
    # so the first line sits above its own date line, closer to it than to the row above.
    tea = txn(110, "STALL/ABCD", "100.00", "", "9,900.00")
    book = txn(134, "HOUSE/ABCD/book@okicici", "100.00", "", "9,800.00")
    lines = [
        Line(0, 100, [w("UPI/DR/1/TEA", 173, 100)]),
        tea,
        Line(0, 124, [w("UPI/DR/2/BOOK", 173, 124)]),
        book,
    ]

    narrations = collect_narrations(lines, [tea, book], COLUMNS)

    assert narrations == ["UPI/DR/1/TEA STALL/ABCD", "UPI/DR/2/BOOK HOUSE/ABCD/book@okicici"]


def test_several_wrapped_lines_below_stay_with_their_row():
    first = txn(100, "PAYMENT", "500.00", "", "9,500.00")
    second = txn(150, "NEXT", "10.00", "", "9,490.00")
    lines = [first, Line(0, 110, [w("TO", 173, 110)]), Line(0, 120, [w("AMAZONPAY", 173, 120)])]

    narrations = collect_narrations([*lines, second], [first, second], COLUMNS)

    assert narrations == ["PAYMENT TO AMAZONPAY", "NEXT"]


def test_a_line_exactly_between_two_rows_stays_with_the_row_above():
    first = txn(100, "SHOP", "500.00", "", "9,500.00")
    second = txn(124, "NEXT", "10.00", "", "9,490.00")
    middle = Line(0, 112, [w("EXTRA", 173, 112)])

    narrations = collect_narrations([first, middle, second], [first, second], COLUMNS)

    assert narrations == ["SHOP EXTRA", "NEXT"]


def test_a_line_at_the_top_of_a_new_page_never_joins_a_row_on_the_page_before():
    last_on_page = txn(700, "SHOP", "500.00", "", "9,500.00")
    top_line = Line(1, 50, [Word("UPI/DR/2/BOOK", 173, 238, 50, 1)])
    first_on_page = Line(
        1,
        60,
        [Word("02-12-2026", 39, 89, 60, 1), Word("HOUSE/ABCD/book@okicici", 173, 288, 60, 1)]
        + [Word("10.00", 385, 410, 60, 1), Word("9,490.00", 512, 552, 60, 1)],
    )

    narrations = collect_narrations(
        [last_on_page, top_line, first_on_page], [last_on_page, first_on_page], COLUMNS
    )

    assert narrations == ["SHOP", "UPI/DR/2/BOOK HOUSE/ABCD/book@okicici"]


def test_builds_transactions_with_direction_amount_and_balance():
    lines = [
        txn(100, "UPI SHOP", "500.00", "", "9,500.00"),
        txn(130, "SALARY", "", "50,000.00", "59,500.00"),
    ]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS, 1_000_000)

    assert result.problems == []
    debit, credit = result.transactions
    assert (debit.direction, debit.amount_paise, debit.balance_paise) == (
        Direction.DEBIT,
        50_000,
        950_000,
    )
    assert (credit.direction, credit.amount_paise) == (Direction.CREDIT, 5_000_000)
    assert credit.narration == "SALARY"


def test_newest_first_statement_comes_out_oldest_first():
    lines = [
        txn(100, "SALARY", "", "50,000.00", "59,500.00"),
        txn(130, "UPI SHOP", "500.00", "", "9,500.00"),
    ]

    result = build_transactions(lines, lines, COLUMNS, Roles(4, 2, 3, newest_first=True))

    assert [t.narration for t in result.transactions] == ["UPI SHOP", "SALARY"]


def test_a_row_whose_balance_does_not_add_up_is_a_problem():
    lines = [
        txn(100, "A", "500.00", "", "9,500.00"),
        txn(130, "B", "100.00", "", "9,000.00"),  # should be 9,400.00
    ]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS)

    assert len(result.transactions) == 1
    assert result.problems[0].row == 1
    assert "expected 940000" in result.problems[0].reason


def test_both_withdrawal_and_deposit_on_one_row_is_a_problem():
    lines = [txn(100, "ODD", "500.00", "500.00", "9,500.00")]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS)

    assert result.problems[0].reason == "both a withdrawal and a deposit"


SINGLE = Roles(balance=4, amount=2)


def test_single_column_direction_comes_from_the_balance():
    lines = [txn(100, "A", "500.00", "", "9,500.00"), txn(130, "B", "1,000.00", "", "10,500.00")]

    result = build_transactions(lines, lines, COLUMNS, SINGLE, opening_balance_paise=1_000_000)

    assert [t.direction for t in result.transactions] == [Direction.DEBIT, Direction.CREDIT]


def test_single_column_first_row_without_opening_balance_or_marker_is_a_problem():
    lines = [txn(100, "A", "500.00", "", "9,500.00"), txn(130, "B", "1,000.00", "", "10,500.00")]

    result = build_transactions(lines, lines, COLUMNS, SINGLE)

    assert result.problems[0].row == 0
    assert "direction unknown" in result.problems[0].reason
    assert result.transactions[0].direction is Direction.CREDIT  # row 1 still works


def test_single_column_first_row_uses_its_marker():
    lines = [
        txn(100, "A", "500.00 Dr", "", "9,500.00"),
        txn(130, "B", "1,000.00 Cr", "", "10,500.00"),
    ]

    result = build_transactions(lines, lines, COLUMNS, SINGLE)

    assert result.problems == []
    assert result.transactions[0].direction is Direction.DEBIT


def test_marker_that_disagrees_with_the_balance_is_a_problem():
    lines = [txn(100, "A", "500.00 Cr", "", "9,500.00")]

    result = build_transactions(lines, lines, COLUMNS, SINGLE, opening_balance_paise=1_000_000)

    assert "marker says credit, balance says debit" in result.problems[0].reason


def test_one_bad_row_is_reported_once_not_on_every_later_row():
    lines = [
        txn(100, "A", "500.00", "", "9,500.00"),
        txn(130, "B", "100.00", "", "9,000.00"),  # wrong: should be 9,400.00
        txn(160, "C", "1,000.00", "", "8,000.00"),  # correct against the printed 9,000.00
    ]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS)

    assert [p.row for p in result.problems] == [1]


def test_rows_without_a_printed_balance_carry_the_expected_balance():
    # Some banks print the balance only on the last transaction of a day.
    lines = [
        txn(100, "A", "500.00", "", "9,500.00"),
        txn(130, "B", "100.00", "", ""),
        txn(160, "C", "100.00", "", "9,300.00"),
    ]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS)

    assert result.problems == []
    assert result.transactions[1].balance_paise is None


def test_cut_detection_uses_each_page_own_right_edge():
    wide = txn(100, "x", "500.00", "", "9,500.00")
    wide.words[2] = w("WIDE/PAGE/ZERO/NARRATION", 173, 100, x1=330)
    narrow = Line(
        1, 100, [Word("01-12-2026", 39, 89, 100, 1), Word("UPI/name@okax", 173, 250, 100, 1)]
    )
    narrow.words.append(Word("9,000.00", 512, 552, 100, 1))
    wrap = Line(1, 110, [Word("is", 173, 183, 110, 1)])

    narrations = collect_narrations([wide, narrow, wrap], [wide, narrow], COLUMNS)

    assert narrations[1] == "UPI/name@okaxis"  # cut at page 1's edge, not page 0's


def test_a_nearby_line_reaching_the_amount_columns_is_not_narration():
    first = txn(100, "SALARY", "", "50,000.00", "60,000.00")
    stray = Line(0, 110, [w("Page", 380, 110), w("1/2", 420, 110)])  # no amount, but too far right

    assert collect_narrations([first, stray], [first], COLUMNS) == ["SALARY"]


def test_a_brought_forward_row_is_skipped_only_when_nothing_moved():
    lines = [
        txn(100, "B/F", "", "", "10,000.00"),
        txn(130, "A", "500.00", "", "9,500.00"),
        txn(160, "NO AMOUNT", "", "", "9,000.00"),  # balance moved but no amount: not safe
    ]

    result = build_transactions(lines, lines, COLUMNS, TWO_COLUMNS)

    assert [t.narration for t in result.transactions] == ["A"]
    assert [p.row for p in result.problems] == [2]
