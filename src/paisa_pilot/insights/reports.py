"""Read rows from the database and run the pure insight functions on them. Read-only."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import Connection, func, select

from paisa_pilot.cardbills.status import BillStatus, Card, bill_statuses
from paisa_pilot.categoriser import payee_key
from paisa_pilot.insights.calendar import SETTLED, MonthCalendar, month_calendar
from paisa_pilot.insights.coverage import AccountCoverage, check_coverage
from paisa_pilot.insights.data import Period, Txn, month_end, month_start, previous_months
from paisa_pilot.insights.emergency import EmergencyCover, emergency_cover
from paisa_pilot.insights.forecast import CardBillDue, Forecast, forecast
from paisa_pilot.insights.ious import (
    Iou,
    IouStatus,
    Repayment,
    apply_ious,
    iou_statuses,
    owed_total,
)
from paisa_pilot.insights.loans import LoanStatus, loan_status
from paisa_pilot.insights.odd_charges import OddCharge, odd_charges
from paisa_pilot.insights.recurring import Recurring, Subscriptions, find_recurring, subscriptions
from paisa_pilot.insights.spending import USUAL_MONTHS, SpendingMonth, spending_month
from paisa_pilot.insights.summary import MonthlySummary, monthly_summary
from paisa_pilot.storage.cards import UnreadEmail, list_bills, list_cards, list_unread
from paisa_pilot.storage.ious import list_ious, list_repayments
from paisa_pilot.storage.loans import dismissed_keys, list_loans
from paisa_pilot.storage.payees import load_names
from paisa_pilot.storage.preferences import UserSettings, list_budgets, load_settings
from paisa_pilot.storage.queries import latest_balances, list_accounts
from paisa_pilot.storage.schema import ious, statements, transactions

HISTORY_MONTHS = 12  # how far back recurring payments and odd charges look
BILLS_SHOWN_DAYS = 60  # card bills due this long ago are still shown


@dataclass(frozen=True)
class RecurringReport:
    subscriptions: Subscriptions
    recurring: tuple[Recurring, ...]  # every repeating payment, rent and EMIs included


@dataclass(frozen=True)
class LoansReport:
    loans: tuple[LoanStatus, ...]
    proposals: tuple[Recurring, ...]  # EMIs found in the statements, not yet confirmed


@dataclass(frozen=True)
class BillsReport:
    bills: tuple[BillStatus, ...]  # due in the last 60 days or later
    unread: tuple[UnreadEmail, ...]
    cards: tuple[Card, ...]
    data_up_to: date | None  # "no payment seen up to" this date


@dataclass(frozen=True)
class TrendLine:
    category: str
    total_paise: int


@dataclass(frozen=True)
class TrendMonth:
    month: date
    complete: bool
    data_to: date
    income_paise: int
    spending_paise: int
    kept_paise: int
    savings_rate_pct: Decimal | None
    lines: tuple[TrendLine, ...]  # categories that count as spending, biggest first


@dataclass(frozen=True)
class IousReport:
    ious: tuple[IouStatus, ...]
    owed_paise: int  # still owed to the owner, all IOUs together


def load_txns(conn: Connection, start: date, end: date) -> list[Txn]:
    t = transactions.c
    rows = conn.execute(
        select(t.id, t.account, t.txn_date, t.direction, t.amount_paise, t.narration, t.category)
        .where(t.txn_date.between(start, end))
        .order_by(t.txn_date, t.id)
    )
    names = load_names(conn)
    return [
        Txn(*row, payee_name=names.get(payee_key(row.narration, row.direction))) for row in rows
    ]


def load_periods(conn: Connection) -> list[Period]:
    """Every statement's period, oldest first. Statements without a period are skipped."""
    s = statements.c
    rows = conn.execute(
        select(s.account, s.period_start, s.period_end)
        .where(s.period_start.is_not(None), s.period_end.is_not(None))
        .order_by(s.period_start, s.id)
    )
    return [Period(*row) for row in rows]


def load_ious(conn: Connection) -> tuple[list[Iou], list[Repayment]]:
    return list_ious(conn), list_repayments(conn)


def coverage_now(conn: Connection, today: date) -> list[AccountCoverage]:
    return check_coverage(load_periods(conn), today, load_settings(conn).stale_data_days)


def latest_dates(conn: Connection, coverage: list[AccountCoverage]) -> dict[str, date]:
    """Per account: the later of its last transaction and its last statement's end."""
    covered = {c.account: c.last_day for c in coverage}
    return {
        a.account: max(a.last_date, covered.get(a.account, a.last_date))
        for a in list_accounts(conn)
    }


def data_up_to(settings: UserSettings, latest: dict[str, date]) -> date | None:
    """Section 7.4: the day the data reaches is the oldest latest day of the liquid accounts
    (every account when none is set), so a lagging savings account is not hidden by a newer
    card. None when there is no data."""
    if not latest:
        return None
    chosen = [a for a in settings.liquid_accounts if a in latest] or list(latest)
    return min(latest[a] for a in chosen)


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
    txns = apply_ious(load_txns(conn, start, max(latest.values())), *load_ious(conn))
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
    start = previous_months(month, HISTORY_MONTHS)[-1]
    txns = load_txns(conn, start, max(month_end(month), *latest.values()))
    last_day = month_end(month)
    upto = [t for t in txns if t.txn_date <= last_day]
    repeats = find_recurring(upto, {account: last_day for account in latest})
    return monthly_summary(
        apply_ious(txns, *load_ious(conn)),
        month,
        coverage,
        load_settings(conn),
        list_budgets(conn),
        recurring={(r.account, r.payee_key) for r in repeats},
    )


def _history(conn: Connection, today: date) -> tuple[list[Txn], dict[str, date], date] | None:
    """Rows from 12 months before the current month, each account's data-up-to date, and
    the current month."""
    settings = load_settings(conn)
    latest = latest_dates(conn, coverage_now(conn, today))
    if not latest:
        return None
    chosen = [a for a in settings.liquid_accounts if a in latest] or list(latest)
    month = month_start(max(latest[a] for a in chosen))
    start = previous_months(month, HISTORY_MONTHS)[-1]
    return load_txns(conn, start, max(latest.values())), latest, month


def recurring_now(conn: Connection, today: date) -> RecurringReport | None:
    history = _history(conn, today)
    if history is None:
        return None
    txns, latest, _ = history
    items = find_recurring(txns, latest)
    loan_payees = {loan.payee_key for loan in list_loans(conn)}
    return RecurringReport(subscriptions(items, loan_payees), tuple(items))


def odd_charges_now(conn: Connection, today: date) -> list[OddCharge]:
    """Alerts for this month and last month, minus the dismissed ones."""
    history = _history(conn, today)
    if history is None:
        return []
    txns, _, month = history
    since = previous_months(month, 1)[0]
    return odd_charges(txns, since, dismissed_keys(conn))


def loans_now(conn: Connection, today: date) -> LoansReport:
    stored = list_loans(conn)
    history = _history(conn, today)
    items = [] if history is None else find_recurring(history[0], history[1])
    taken = {loan.payee_key for loan in stored}
    proposals = tuple(
        r for r in items if r.category == "emi" and r.active and r.payee_key not in taken
    )
    return LoansReport(tuple(loan_status(loan) for loan in stored), proposals)


def emergency_now(conn: Connection, today: date) -> EmergencyCover | None:
    history = _history(conn, today)
    if history is None:
        return None
    txns, _, month = history
    balances, no_balance = latest_balances(conn)
    return emergency_cover(
        balances,
        no_balance,
        apply_ious(txns, *load_ious(conn)),
        coverage_now(conn, today),
        load_settings(conn),
        month,
        today,
    )


def _recent_bills(conn: Connection, txns: list[Txn], today: date) -> list[BillStatus]:
    """Bills due in the last 60 days or later, each matched against the statements."""
    statuses = bill_statuses(list_bills(conn), list_cards(conn), txns, today)
    oldest = today - timedelta(days=BILLS_SHOWN_DAYS)
    return [s for s in statuses if s.due_date >= oldest]


def bills_now(conn: Connection, today: date) -> BillsReport:
    history = _history(conn, today)
    txns, up_to = ([], None) if history is None else (history[0], max(history[1].values()))
    return BillsReport(
        bills=tuple(_recent_bills(conn, txns, today)),
        unread=tuple(list_unread(conn)),
        cards=tuple(list_cards(conn)),
        data_up_to=up_to,
    )


def forecast_now(conn: Connection, today: date) -> Forecast | None:
    """Unpaid card bills come off the forecast once any card is set up."""
    history = _history(conn, today)
    if history is None:
        return None
    txns, latest, _ = history
    balances, no_balance = latest_balances(conn)
    items = find_recurring(txns, latest)
    bills = [
        CardBillDue(s.card, s.due_date, s.total_paise, s.status in SETTLED)
        for s in _recent_bills(conn, txns, today)
    ]
    return forecast(
        balances,
        no_balance,
        txns,
        items,
        load_settings(conn),
        today,
        card_bills=bills,
        card_bills_tracked=bool(list_cards(conn)),
    )


def calendar_of(conn: Connection, month: date, today: date) -> MonthCalendar | None:
    """None when no statement covers the month: no data, before the first transaction, or
    more than a month past where the data ends."""
    history = _history(conn, today)
    if history is None:
        return None
    history_txns, latest, _ = history
    settings = load_settings(conn)
    data_to = data_up_to(settings, latest)
    if data_to is None:
        return None
    first = conn.execute(select(func.min(transactions.c.txn_date))).scalar()
    next_month = month_end(month_start(data_to)) + timedelta(days=1)
    if first is None or month < month_start(first) or month > next_month:
        return None
    txns = apply_ious(load_txns(conn, month, month_end(month)), *load_ious(conn))
    forecast = forecast_now(conn, today)
    return month_calendar(
        txns,
        month,
        data_to,
        today,
        settings.count_card_payments,
        _recent_bills(conn, history_txns, today),
        find_recurring(history_txns, latest),
        None if forecast is None else forecast.salary_date,
    )


def trend_of(conn: Connection, today: date, months: int) -> list[TrendMonth]:
    """The last `months` months up to the current one, oldest first. Months without data
    are left out."""
    current = spending_now(conn, today)
    if current is None:
        return []
    result = []
    for month in [*reversed(previous_months(current.month, months - 1)), current.month]:
        summary = summary_of(conn, month, today)
        if summary is None:
            continue
        result.append(
            TrendMonth(
                month=summary.month,
                complete=summary.complete,
                data_to=summary.data_to,
                income_paise=summary.income_paise,
                spending_paise=summary.spending_paise,
                kept_paise=summary.income_paise - summary.spending_paise,
                savings_rate_pct=summary.savings_rate_pct,
                lines=tuple(
                    TrendLine(line.category, line.total_paise)
                    for line in summary.lines
                    if line.counted
                ),
            )
        )
    return result


def ious_now(conn: Connection, today: date) -> IousReport:
    """Every IOU, with rows back to the oldest one so an old IOU still shows."""
    history = _history(conn, today)
    if history is None:
        return IousReport((), 0)
    txns, latest, month = history
    start = previous_months(month, HISTORY_MONTHS)[-1]
    oldest = conn.execute(
        select(func.min(transactions.c.txn_date)).join(ious, ious.c.txn_id == transactions.c.id)
    ).scalar()
    if oldest is not None and oldest < start:
        txns = load_txns(conn, oldest, max(latest.values()))
    statuses = iou_statuses(*load_ious(conn), txns, dismissed_keys(conn))
    return IousReport(tuple(statuses), owed_total(statuses))


def iou_candidates(conn: Connection, today: date) -> list[Txn]:
    """Transfers to people, not yet marked, newest first."""
    history = _history(conn, today)
    if history is None:
        return []
    marked = {iou.txn_id for iou in list_ious(conn)}
    rows = [
        t
        for t in history[0]
        if t.direction == "debit" and t.category == "person_transfer" and t.id not in marked
    ]
    return sorted(rows, key=lambda t: (t.txn_date, t.id), reverse=True)
