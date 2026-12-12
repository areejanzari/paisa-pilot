"""Read rows from the database and run the pure insight functions on them. Read-only."""

from dataclasses import replace
from datetime import date

from sqlalchemy import Connection, select

from paisa_pilot.insights.coverage import AccountCoverage, check_coverage
from paisa_pilot.insights.data import Period, Txn, month_end, month_start, previous_months
from paisa_pilot.insights.spending import USUAL_MONTHS, SpendingMonth, spending_month
from paisa_pilot.insights.summary import MonthlySummary, monthly_summary
from paisa_pilot.storage.preferences import list_budgets, load_settings
from paisa_pilot.storage.queries import list_accounts
from paisa_pilot.storage.schema import statements, transactions


def load_txns(conn: Connection, start: date, end: date) -> list[Txn]:
    t = transactions.c
    rows = conn.execute(
        select(t.id, t.account, t.txn_date, t.direction, t.amount_paise, t.narration, t.category)
        .where(t.txn_date.between(start, end))
        .order_by(t.txn_date, t.id)
    )
    return [Txn(*row) for row in rows]


def load_periods(conn: Connection) -> list[Period]:
    """Every statement's period, oldest first. Statements without a period are skipped."""
    s = statements.c
    rows = conn.execute(
        select(s.account, s.period_start, s.period_end)
        .where(s.period_start.is_not(None), s.period_end.is_not(None))
        .order_by(s.period_start, s.id)
    )
    return [Period(*row) for row in rows]


def coverage_now(conn: Connection, today: date) -> list[AccountCoverage]:
    return check_coverage(load_periods(conn), today, load_settings(conn).stale_data_days)


def latest_dates(conn: Connection, coverage: list[AccountCoverage]) -> dict[str, date]:
    """Per account: the later of its last transaction and its last statement's end."""
    covered = {c.account: c.last_day for c in coverage}
    return {
        a.account: max(a.last_date, covered.get(a.account, a.last_date))
        for a in list_accounts(conn)
    }


def spending_now(conn: Connection, today: date) -> SpendingMonth | None:
    """The current month (section 7.4: picked from the liquid accounts' latest data)."""
    settings = load_settings(conn)
    coverage = coverage_now(conn, today)
    latest = latest_dates(conn, coverage)
    if not latest:
        return None
    chosen = [a for a in settings.liquid_accounts if a in latest] or list(latest)
    month = month_start(max(latest[a] for a in chosen))
    start = previous_months(month, USUAL_MONTHS)[-1]
    txns = load_txns(conn, start, max(latest.values()))
    result = spending_month(txns, coverage, settings, list_budgets(conn), today)
    if result is None:
        return None
    # Accounts whose rows all end before `start` were not loaded; they are behind too.
    behind = sorted(set(result.behind) | {a for a, last in latest.items() if last < month})
    return replace(result, behind=tuple(behind))


def summary_of(conn: Connection, month: date, today: date) -> MonthlySummary | None:
    coverage = coverage_now(conn, today)
    latest = latest_dates(conn, coverage)
    if not latest:
        return None
    # Rows after the month are loaded too: they show how far each account's data runs.
    start = previous_months(month, USUAL_MONTHS)[-1]
    txns = load_txns(conn, start, max(month_end(month), *latest.values()))
    return monthly_summary(txns, month, coverage, load_settings(conn), list_budgets(conn))
