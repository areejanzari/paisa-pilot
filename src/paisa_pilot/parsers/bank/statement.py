from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum

from paisa_pilot.parsers.bank.columns import find_columns
from paisa_pilot.parsers.bank.layout import Word, find_transaction_lines, group_lines
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.roles import Verdict, find_roles, read_cells
from paisa_pilot.parsers.bank.rows import Problem, build_transactions, merge_markers
from paisa_pilot.parsers.bank.summary import read_period, read_summary


class Status(StrEnum):
    VERIFIED = "verified"  # every row adds up, and the summary confirms the whole statement
    PARTIAL = "partial"  # every row adds up, but no summary confirms the first row or the ends
    FAILED = "failed"  # something did not add up, or the statement could not be read


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class StatementResult:
    status: Status
    transactions: list[Transaction] = field(default_factory=list)
    summary: StatementSummary = field(default_factory=StatementSummary)
    period: tuple[date, date] | None = None
    checks: list[Check] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # things that reduced verification
    reason: str | None = None  # why reading stopped early, when it did


def reconcile(
    transactions: list[Transaction], summary: StatementSummary, problems: list[Problem]
) -> list[Check]:
    """Compare the transactions against every figure the statement printed about them."""
    debits = [t.amount_paise for t in transactions if t.direction is Direction.DEBIT]
    credits = [t.amount_paise for t in transactions if t.direction is Direction.CREDIT]
    checks = [Check("rows", not problems, f"{len(problems)} row(s) did not add up")]

    if summary.opening_balance_paise is not None and summary.closing_balance_paise is not None:
        expected = summary.opening_balance_paise + sum(credits) - sum(debits)
        checks.append(
            Check(
                "balance",
                expected == summary.closing_balance_paise,
                f"opening + deposits - withdrawals = {expected}, "
                f"closing = {summary.closing_balance_paise}",
            )
        )
    balances = [t.balance_paise for t in transactions if t.balance_paise is not None]
    if summary.closing_balance_paise is not None and balances:
        checks.append(
            Check(
                "closing balance",
                balances[-1] == summary.closing_balance_paise,
                f"last row {balances[-1]}, printed closing {summary.closing_balance_paise}",
            )
        )
    for name, printed, actual in (
        ("total withdrawals", summary.total_withdrawals_paise, sum(debits)),
        ("total deposits", summary.total_deposits_paise, sum(credits)),
        ("withdrawal count", summary.withdrawal_count, len(debits)),
        ("deposit count", summary.deposit_count, len(credits)),
    ):
        if printed is not None:
            checks.append(Check(name, printed == actual, f"printed {printed}, found {actual}"))
    return checks


def decide(checks: list[Check]) -> Status:
    if not all(check.passed for check in checks):
        return Status.FAILED
    names = {check.name for check in checks}
    # Either of these covers the whole statement, including its first and last rows.
    if "balance" in names or {"total withdrawals", "total deposits"} <= names:
        return Status.VERIFIED
    return Status.PARTIAL


def parse_statement(words: list[Word]) -> StatementResult:
    """Read a bank statement from its words, and say how far the result can be trusted."""
    # Markers first: every later step must see '500.00 Dr' as one word.
    lines = [merge_markers(line) for line in group_lines(words)]

    period_read = read_period(lines)
    notes = []
    if len(period_read.candidates) > 1:
        notes.append(f"{len(period_read.candidates)} different date ranges; period not used")

    transaction_lines = find_transaction_lines(lines, period_read.period)
    if not transaction_lines:
        return StatementResult(Status.FAILED, notes=notes, reason="no transaction rows found")

    columns = find_columns(transaction_lines)
    summary_read = read_summary(lines, transaction_lines)
    summary = summary_read.summary
    notes += [f"{name} printed with different values; not used" for name in summary_read.conflicts]

    rows = read_cells(transaction_lines, columns)
    found = find_roles(rows, columns, opening_balance_paise=summary.opening_balance_paise)
    if found.verdict is not Verdict.FOUND or found.roles is None:
        return StatementResult(
            Status.FAILED,
            summary=summary,
            period=period_read.period,
            notes=notes,
            reason=f"could not tell the amount columns apart: {found.verdict}",
        )

    built = build_transactions(
        lines, transaction_lines, columns, found.roles, summary.opening_balance_paise
    )
    checks = reconcile(built.transactions, summary, built.problems)
    return StatementResult(
        status=decide(checks),
        transactions=built.transactions,
        summary=summary,
        period=period_read.period,
        checks=checks,
        problems=built.problems,
        notes=notes,
    )
