from paisa_pilot.parsers.bank.columns import Amount, Column, ColumnKind, find_columns
from paisa_pilot.parsers.bank.layout import Line, Word
from paisa_pilot.parsers.bank.roles import (
    Roles,
    Row,
    Verdict,
    agree,
    balance_of,
    find_roles,
    read_cells,
)


def a(paise: int) -> Amount:
    return Amount(paise)


def rows_of(*cells: dict[int, Amount]) -> list[Row]:
    return [Row(cells=dict(c)) for c in cells]


def columns_with(amount_count: int) -> list[Column]:
    """Two date columns (indexes 0, 1) followed by amount columns (indexes 2, 3, ...)."""
    dates = [Column(ColumnKind.DATE, 39, 39, 5), Column(ColumnKind.DATE, 110, 110, 5)]
    amounts = [
        Column(ColumnKind.AMOUNT, 400 + 70 * i, 400 + 70 * i, 5) for i in range(amount_count)
    ]
    return dates + amounts


# Withdrawal at 2, deposit at 3, balance at 4. Empty cells are simply missing.
STATEMENT = [
    {2: a(10_000), 4: a(90_000)},
    {2: a(25_000), 4: a(65_000)},
    {3: a(50_000), 4: a(115_000)},
    {2: a(5_000), 3: a(0), 4: a(110_000)},
]


def test_labels_withdrawal_deposit_and_balance_from_the_math():
    result = find_roles(rows_of(*STATEMENT), columns_with(3))

    assert result.verdict is Verdict.FOUND
    assert result.roles == Roles(balance=4, withdrawal=2, deposit=3)
    assert (result.score.matched, result.score.checked) == (3, 3)


def test_column_order_on_the_page_does_not_matter():
    # Same statement, printed as balance (2), deposit (3), withdrawal (4).
    swap = {2: 4, 3: 3, 4: 2}
    reordered = [{swap[k]: v for k, v in row.items()} for row in STATEMENT]

    result = find_roles(rows_of(*reordered), columns_with(3))

    assert result.roles == Roles(balance=2, withdrawal=4, deposit=3)


def test_extra_numeric_column_is_ignored():
    # Column 5 holds something unrelated, like a charge or a rate.
    with_extra = [{**row, 5: a(1_800 + 100 * i)} for i, row in enumerate(STATEMENT)]

    result = find_roles(rows_of(*with_extra), columns_with(4))

    assert result.verdict is Verdict.FOUND
    assert result.roles == Roles(balance=4, withdrawal=2, deposit=3)


def test_single_amount_column_with_balance():
    rows = rows_of(
        {2: a(10_000), 3: a(90_000)},
        {2: a(25_000), 3: a(65_000)},
        {2: a(50_000), 3: a(115_000)},
        {2: a(15_000), 3: a(100_000)},
    )

    result = find_roles(rows, columns_with(2))

    assert result.verdict is Verdict.FOUND
    assert result.roles == Roles(balance=3, amount=2)


def test_newest_first_statement_is_detected():
    result = find_roles(rows_of(*STATEMENT[::-1]), columns_with(3))

    assert result.roles == Roles(balance=4, withdrawal=2, deposit=3, newest_first=True)


def test_no_deposits_with_an_extra_empty_column_is_ambiguous():
    # Only withdrawals, and two amount columns (3 and 5) that are always empty:
    # nothing in the math can say which of them is the deposit column.
    rows = rows_of(
        {2: a(10_000), 4: a(90_000)},
        {2: a(25_000), 4: a(65_000)},
        {2: a(5_000), 4: a(60_000)},
        {2: a(1_000), 4: a(59_000)},
    )

    result = find_roles(rows, columns_with(4))

    assert result.verdict is Verdict.AMBIGUOUS
    assert result.rivals


def test_no_deposits_with_three_columns_is_not_ambiguous():
    # A single-amount reading and the two-column reading agree here, so no conflict.
    rows = rows_of(
        {2: a(10_000), 3: a(0), 4: a(90_000)},
        {2: a(25_000), 3: a(0), 4: a(65_000)},
        {2: a(5_000), 3: a(0), 4: a(60_000)},
        {2: a(1_000), 3: a(0), 4: a(59_000)},
    )

    result = find_roles(rows, columns_with(3))

    assert result.verdict is Verdict.FOUND
    assert result.roles == Roles(balance=4, withdrawal=2, deposit=3)


def test_too_few_rows_is_reported_not_guessed():
    result = find_roles(rows_of(*STATEMENT[:2]), columns_with(3))

    assert result.verdict is Verdict.TOO_FEW_ROWS


def test_balance_that_never_adds_up_is_no_fit():
    rows = rows_of(
        {2: a(10_000), 3: a(0), 4: a(90_000)},
        {2: a(10_000), 3: a(0), 4: a(12_345)},
        {2: a(10_000), 3: a(0), 4: a(77_777)},
        {2: a(10_000), 3: a(0), 4: a(5_555)},
    )

    assert find_roles(rows, columns_with(3)).verdict is Verdict.NO_FIT


def test_a_missing_transaction_is_found_and_pointed_at():
    # A 20,000.00 withdrawal is missing just before row 5, so its balance jumps.
    rows = [
        *STATEMENT,
        {2: a(10_000), 4: a(100_000)},
        {2: a(10_000), 4: a(70_000)},
        {2: a(10_000), 4: a(60_000)},
        {2: a(10_000), 4: a(50_000)},
        {2: a(10_000), 4: a(40_000)},
        {2: a(10_000), 4: a(30_000)},
        {2: a(10_000), 4: a(20_000)},
    ]

    result = find_roles(rows_of(*rows), columns_with(3))

    assert result.verdict is Verdict.FOUND
    assert result.score.failures == (5,)


def test_two_values_in_one_cell_are_flagged_not_overwritten():
    rows = rows_of(*STATEMENT)
    rows[1].clashes.add(2)  # as read_cells would record it

    result = find_roles(rows, columns_with(3))

    assert result.score.unreadable == (1,)
    assert 1 not in result.score.failures


def test_agree_treats_single_amount_as_part_of_two_columns():
    assert agree(Roles(4, amount=2), Roles(4, withdrawal=2, deposit=3))
    assert not agree(Roles(4, withdrawal=2, deposit=3), Roles(4, withdrawal=2, deposit=5))
    assert not agree(Roles(4, amount=2), Roles(3, amount=2))


def test_overdrawn_balance_is_negative():
    assert balance_of(Amount(500_000, "dr")) == -500_000
    assert balance_of(Amount(-500_000)) == -500_000
    assert balance_of(Amount(500_000, "cr")) == 500_000
    assert balance_of(None) is None


def _line(top: float, withdrawal: str, balance: str) -> Line:
    words = [
        Word("01-12-2026", 39, 89, top, 0),
        Word("UPI/DR/1", 173, 213, top, 0),
        Word(withdrawal, 410 - 5 * len(withdrawal), 410, top, 0),
        Word(balance, 552 - 5 * len(balance), 552, top, 0),
    ]
    return Line(page=0, top=top, words=words)


def test_read_cells_places_amounts_from_real_word_positions():
    lines = [
        _line(100, "100.00", "900.00"),
        _line(130, "50.00", "850.00"),
        _line(160, "25", "825.00"),
    ]
    columns = find_columns(lines)

    cells = read_cells(lines, columns)

    assert cells[2].cells == {1: Amount(2_500), 2: Amount(82_500)}  # bare "25" still read


def test_read_cells_records_a_clash_instead_of_overwriting():
    lines = [
        _line(100, "100.00", "900.00"),
        _line(130, "50.00", "850.00"),
        _line(160, "25.00", "825.00"),
    ]
    columns = find_columns(lines)
    lines[0].words.append(Word("7.00", 380, 409, 100, 0))  # a second value in the withdrawal column

    row = read_cells(lines, columns)[0]

    assert row.clashes == {1}
    assert row.get(1) is None


def test_opening_balance_counts_as_a_row_for_short_statements():
    two_rows = rows_of(*STATEMENT[:2])

    without = find_roles(two_rows, columns_with(3))
    with_opening = find_roles(two_rows, columns_with(3), opening_balance_paise=100_000)

    assert without.verdict is Verdict.TOO_FEW_ROWS
    assert with_opening.score.checked == 2  # opening -> row 0 -> row 1
