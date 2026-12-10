from datetime import date

from paisa_pilot.parsers.bank.layout import Word
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.rows import Problem
from paisa_pilot.parsers.bank.statement import Status, decide, parse_statement, reconcile


class Page:
    """Builds the words of an invented statement, the way pdfplumber would return them."""

    def __init__(self) -> None:
        self.words: list[Word] = []
        self.top = 40.0

    def line(self, *items: tuple[str, float] | tuple[str, None, float], gap: float = 14) -> None:
        """Each item is (text, left_x) or (text, None, right_x) for a right-aligned amount."""
        for item in items:
            text = item[0]
            if len(item) == 2:
                x0 = item[1]
                x1 = x0 + 5 * len(text)
            else:
                x1 = item[2]
                x0 = x1 - 5 * len(text)
            self.words.append(Word(text, x0, x1, self.top, 0))
        self.top += gap

    def row(self, day: str, narration: str, withdrawal: str, deposit: str, balance: str) -> None:
        items = [(day, 39), (day, 110)]
        items += [(part, 173 + 45 * i) for i, part in enumerate(narration.split())]
        for text, edge in ((withdrawal, 410), (deposit, 480), (balance, 552)):
            if text:
                items.append((text, None, edge))
        self.line(*items)


def two_column_statement(closing: str = "9,300.00") -> Page:
    page = Page()
    page.line(
        ("Statement", 40), ("period", 100), ("01-Nov-2026", 150), ("to", 210), ("30-Nov-2026", 230)
    )
    page.line(("Opening", 40), ("Balance", 90), ("10,000.00", 150))
    page.line(
        ("Date", 39),
        ("Value", 110),
        ("Narration", 173),
        ("Withdrawals", 360),
        ("Deposits", 440),
        ("Balance", 510),
    )
    page.row("01-11-2026", "B/F", "", "", "10,000.00")
    page.row("03-11-2026", "UPI/DR/1/SHOP", "500.00", "", "9,500.00")
    page.row("10-11-2026", "NEFT SALARY", "", "1,000.00", "10,500.00")
    page.row("15-11-2026", "UPI/DR/2/name@okax", "1,000.00", "", "9,500.00")
    page.line(("is", 173), gap=14)  # wrapped narration
    page.row("20-11-2026", "ATM WDL", "200.00", "", "9,300.00")
    page.line(
        ("Total", 40),
        ("Debits", 90),
        ("1,700.00", 150),
        ("Total", 230),
        ("Credits", 280),
        ("1,000.00", 340),
        gap=20,
    )
    page.line(("Closing", 40), ("Balance", 90), (closing, 150))
    return page


def test_parses_and_verifies_a_two_column_statement():
    result = parse_statement(two_column_statement().words)

    assert result.status is Status.VERIFIED, result.checks
    assert result.period == (date(2026, 11, 1), date(2026, 11, 30))
    assert [t.amount_paise for t in result.transactions] == [50_000, 100_000, 100_000, 20_000]
    assert [t.direction for t in result.transactions] == [
        Direction.DEBIT,
        Direction.CREDIT,
        Direction.DEBIT,
        Direction.DEBIT,
    ]
    assert result.transactions[2].narration == "UPI/DR/2/name@okaxis"
    assert all(check.passed for check in result.checks)


def test_a_closing_balance_that_does_not_match_fails_the_statement():
    result = parse_statement(two_column_statement(closing="9,400.00").words)

    assert result.status is Status.FAILED
    failed = [check.name for check in result.checks if not check.passed]
    assert failed == ["balance", "closing balance"]


def test_single_column_with_separate_dr_cr_words():
    # Proves merge_markers runs in the pipeline: 'Dr' and 'Cr' are separate words here.
    page = Page()
    page.line(("Opening", 40), ("Balance", 90), ("10,000.00", 150))
    rows = [
        ("02-11-2026", "UPI SHOP", "500.00", "Dr", "9,500.00"),
        ("05-11-2026", "SALARY", "2,000.00", "Cr", "11,500.00"),
        ("09-11-2026", "RENT", "3,000.00", "Dr", "8,500.00"),
        ("12-11-2026", "REFUND", "100.00", "Cr", "8,600.00"),
    ]
    for day, narration, amount, marker, balance in rows:
        items = [(day, 39)] + [(part, 120 + 45 * i) for i, part in enumerate(narration.split())]
        items += [(amount, None, 400), (marker, 403), (balance, None, 552)]
        page.line(*items)
    page.line(("Closing", 40), ("Balance", 90), ("8,600.00", 150), gap=20)

    result = parse_statement(page.words)

    assert result.status is Status.VERIFIED, (result.reason, result.checks, result.problems)
    assert [t.direction for t in result.transactions] == [
        Direction.DEBIT,
        Direction.CREDIT,
        Direction.DEBIT,
        Direction.CREDIT,
    ]


def test_without_a_summary_the_statement_is_only_partial():
    page = Page()
    page.row("03-11-2026", "A", "500.00", "", "9,500.00")
    page.row("10-11-2026", "B", "", "1,000.00", "10,500.00")
    page.row("15-11-2026", "C", "1,000.00", "", "9,500.00")
    page.row("20-11-2026", "D", "200.00", "", "9,300.00")

    result = parse_statement(page.words)

    assert result.status is Status.PARTIAL
    assert len(result.transactions) == 4


def test_no_transactions_fails_with_a_reason():
    page = Page()
    page.line(("Account", 40), ("Statement", 100))

    result = parse_statement(page.words)

    assert result.status is Status.FAILED
    assert result.reason == "no transaction rows found"


def _txn(direction: Direction, paise: int) -> Transaction:
    return Transaction(
        txn_date=date(2026, 11, 1), narration="x", direction=direction, amount_paise=paise
    )


def test_reconcile_compares_totals_and_counts():
    transactions = [_txn(Direction.DEBIT, 500), _txn(Direction.CREDIT, 200)]
    summary = StatementSummary(
        total_withdrawals_paise=500, total_deposits_paise=200, withdrawal_count=1, deposit_count=2
    )

    checks = {c.name: c.passed for c in reconcile(transactions, summary, [])}

    assert checks == {
        "rows": True,
        "total withdrawals": True,
        "total deposits": True,
        "withdrawal count": True,
        "deposit count": False,
    }


def test_row_problems_fail_the_statement_even_if_totals_match():
    checks = reconcile([], StatementSummary(), [Problem(3, "no amount")])

    assert decide(checks) is Status.FAILED


def test_a_wrong_closing_balance_fails_even_without_an_opening_balance():
    transactions = [
        Transaction(
            txn_date=date(2026, 11, 1),
            narration="x",
            direction=Direction.DEBIT,
            amount_paise=500,
            balance_paise=9_500,
        )
    ]

    checks = reconcile(transactions, StatementSummary(closing_balance_paise=9_400), [])

    assert [(c.name, c.passed) for c in checks] == [("rows", True), ("closing balance", False)]
