import pytest

from paisa_pilot.parsers.bank.columns import (
    Amount,
    ColumnKind,
    cluster,
    column_for,
    find_columns,
    parse_amount,
)
from paisa_pilot.parsers.bank.layout import Line, Word


def w(text: str, x0: float, x1: float, top: float) -> Word:
    """A word at an exact position. Amounts need a precise right edge (x1)."""
    return Word(text=text, x0=x0, x1=x1, top=top, page=0)


def row(top: float, withdrawal: str, deposit: str, balance: str, wd_x1: float = 410) -> Line:
    """One invented transaction row: txn date, value date, narration, then three amounts.

    The amounts are right-aligned like a real statement: every value in a column
    shares the same right edge, whatever its width. wd_x1 lets a test nudge the
    withdrawal edge a little, the way real PDFs drift by a few points.
    """
    return Line(
        page=0,
        top=top,
        words=[
            w("01-12-2026", 39, 89, top),
            w("01-12-2026", 110, 160, top),
            w("UPI/DR/123", 173, 223, top),
            w(withdrawal, wd_x1 - 5 * len(withdrawal), wd_x1, top),
            w(deposit, 480 - 5 * len(deposit), 480, top),
            w(balance, 552 - 5 * len(balance), 552, top),
        ],
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("24,000.00", Amount(2_400_000)),
        ("-500.00", Amount(-50_000)),
        ("(250.00)", Amount(-25_000)),
        ("₹1,200.00", Amount(120_000)),
        ("Rs. 500.00", Amount(50_000)),
        ("INR 500", Amount(50_000)),
        ("500.00 Dr", Amount(50_000, "dr")),
        ("1,000.00Cr", Amount(100_000, "cr")),
    ],
)
def test_parse_amount_reads_common_formats(text, expected):
    assert parse_amount(text) == expected


@pytest.mark.parametrize("text", ["500", "2026", "1", "abc", "UPI/DR/1", "01-12-2026", ""])
def test_strict_parsing_rejects_bare_numbers_and_text(text):
    assert parse_amount(text, strict=True) is None


def test_relaxed_parsing_accepts_bare_numbers():
    assert parse_amount("500", strict=False) == Amount(50_000)


def test_cluster_groups_edges_and_keeps_their_rows():
    points = [(403, 0), (413, 1), (410, 2), (480, 0), (474, 1)]

    groups = cluster(points, gap=8)

    assert [[edge for edge, _ in g] for g in groups] == [[403, 410, 413], [474, 480]]
    assert [{line for _, line in g} for g in groups] == [{0, 1, 2}, {0, 1}]


def test_finds_two_date_columns_and_three_amount_columns():
    lines = [
        row(100, "24,000.00", "0.00", "914.89", wd_x1=413),
        row(130, "50.00", "0.00", "864.89", wd_x1=403),
        row(160, "0.00", "1,000.00", "1,864.89", wd_x1=409),
    ]

    kinds = [c.kind for c in find_columns(lines)]

    assert kinds == [ColumnKind.DATE] * 2 + [ColumnKind.AMOUNT] * 3


def test_support_counts_rows_not_words():
    lines = [
        row(100, "10.00", "0.00", "90.00"),
        row(130, "20.00", "0.00", "70.00"),
        row(160, "30.00", "0.00", "40.00"),
    ]
    # Two stray amounts in the same spot on ONE row: 2 words, but only 1 row.
    lines[0].words += [w("1.00", 280, 300, 100), w("2.00", 282, 302, 100)]

    stray = [c for c in find_columns(lines) if c.low == 300]

    assert len(stray) == 1
    assert stray[0].support == 1


def test_amounts_are_assigned_to_columns_by_right_edge():
    lines = [row(100, "10.00", "0.00", "90.00"), row(130, "20.00", "0.00", "70.00")]
    columns = find_columns(lines)

    assert column_for(w("1,23,456.00", 340, 411, 200), columns) == 2
    assert column_for(w("500", 465, 480, 200), columns) == 3  # bare number, known column
    assert column_for(w("UPI/DR/1", 200, 240, 200), columns) is None
    assert column_for(w("99.00", 600, 640, 200), columns) is None  # outside every column


def test_a_sparse_deposit_column_is_kept():
    # Most banks leave empty cells blank. One deposit in five rows is still a column.
    lines = [
        row(100, "10.00", "", "90.00"),
        row(130, "20.00", "", "70.00"),
        row(160, "", "500.00", "570.00"),
        row(190, "30.00", "", "540.00"),
        row(220, "40.00", "", "500.00"),
    ]

    amount_columns = [c for c in find_columns(lines) if c.kind is ColumnKind.AMOUNT]

    assert [c.support for c in amount_columns] == [4, 1, 5]


def test_a_date_column_needs_most_rows():
    lines = [row(100 + 30 * i, "10.00", "0.00", "90.00") for i in range(5)]
    # A date-like word in the same spot on 2 of 5 rows (40%) is not a date column.
    for line in lines[:2]:
        line.words.append(w("05-12-2026", 250, 300, line.top))

    date_columns = [c for c in find_columns(lines) if c.kind is ColumnKind.DATE]

    assert len(date_columns) == 2
