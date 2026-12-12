"""Payments that repeat: subscriptions, EMIs, rent. Found from the dates and amounts alone."""

import calendar
from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.data import Txn, display_name

Cadence = Literal["monthly", "weekly"]
WEEKLY_GAP = (6, 8)  # days between weekly charges
NEXT_MONTH_GAP = (20, 40)  # days, for a charge in the next calendar month (late or early)
SKIPPED_MONTH_GAP = (50, 70)  # days, when one month in between has no charge
ACTIVE_DAYS: dict[Cadence, int] = {"monthly": 40, "weekly": 10}
MIN_CHARGES = 3
RISE_WINDOW_DAYS = 90
NOT_SUBSCRIPTIONS = frozenset(
    {
        Category.RENT,
        Category.EMI,
        Category.INVESTMENT,
        Category.CASH,
        Category.SELF_TRANSFER,
        Category.CARD_PAYMENT,
        Category.PERSON_TRANSFER,
    }
)


@dataclass(frozen=True)
class PriceRise:
    previous_paise: int
    latest_paise: int
    since: date  # first charge at the new price


@dataclass(frozen=True)
class Recurring:
    payee_key: str
    name: str
    account: str
    category: str | None
    cadence: Cadence
    charges: int  # in the latest unbroken run
    first_date: date
    last_date: date
    median_paise: int
    latest_paise: int
    monthly_paise: int  # what it costs per month
    usual_day: int  # day of month (monthly) or ISO weekday, Monday = 1 (weekly)
    next_date: date
    active: bool
    price_rise: PriceRise | None


@dataclass(frozen=True)
class Subscriptions:
    active: tuple[Recurring, ...]
    monthly_total_paise: int
    price_rises: int


def lower_median(values: Sequence[int]) -> int:
    ordered = sorted(values)
    return ordered[(len(ordered) - 1) // 2]


def _months(day: date) -> int:
    return day.year * 12 + day.month


def _fits(cadence: Cadence, earlier: date, later: date) -> bool:
    days = (later - earlier).days
    if cadence == "weekly":
        return WEEKLY_GAP[0] <= days <= WEEKLY_GAP[1]
    step = _months(later) - _months(earlier)
    low, high = {1: NEXT_MONTH_GAP, 2: SKIPPED_MONTH_GAP}.get(step, (1, 0))
    return low <= days <= high


def latest_run(rows: Sequence[Txn], cadence: Cadence) -> list[Txn]:
    """The newest rows, walking back while each gap fits the cadence. A monthly run moves
    one calendar month at a time, a few days early or late, and may skip a single month
    (a missing statement). Rows must have one charge per day."""
    run = [rows[-1]]
    for row in reversed(rows[:-1]):
        if _fits(cadence, row.txn_date, run[0].txn_date):
            run.insert(0, row)
        else:
            break
    return run


def _steady(rows: Sequence[Txn]) -> bool:
    """Every amount within 10% of the middle amount."""
    median = lower_median([t.amount_paise for t in rows])
    return all(abs(t.amount_paise - median) * 10 <= median for t in rows)


def _steady_tail(rows: Sequence[Txn]) -> int:
    """How many of the newest rows share a steady price."""
    size = 1
    while size < len(rows) and _steady(rows[-size - 1 :]):
        size += 1
    return size


def priced_run(run: Sequence[Txn]) -> tuple[list[Txn], int]:
    """The run cut to its steady prices, and how many newest rows are at the latest price.

    A single odd latest charge is left out until it repeats. A price that stepped by more
    than 10% keeps the run when both the old and the new price were each seen at least twice.
    """
    rows = list(run)
    tail = _steady_tail(rows)
    if tail == 1 and len(rows) > 1:
        rows = rows[:-1]
        tail = _steady_tail(rows)
    if tail == len(rows):
        return rows, tail
    before = _steady_tail(rows[:-tail])
    if tail >= 2 and before >= 2:
        return rows[-tail - before :], tail
    return rows[-tail:], tail


def next_month_on(day: int, after: date) -> date:
    year, month = (after.year + 1, 1) if after.month == 12 else (after.year, after.month + 1)
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def price_rise(run: Sequence[Txn], as_of: date) -> PriceRise | None:
    latest = run[-1].amount_paise
    index = len(run) - 1
    while index > 0 and run[index - 1].amount_paise == latest:
        index -= 1
    if index == 0:
        return None
    previous, since = run[index - 1].amount_paise, run[index].txn_date
    if latest * 100 > previous * 101 and (as_of - since).days <= RISE_WINDOW_DAYS:
        return PriceRise(previous, latest, since)
    return None


def _stepped_rise(run: Sequence[Txn], tail: int, as_of: date) -> PriceRise | None:
    previous, latest, since = run[-tail - 1].amount_paise, run[-1].amount_paise, run[-tail]
    if latest > previous and (as_of - since.txn_date).days <= RISE_WINDOW_DAYS:
        return PriceRise(previous, latest, since.txn_date)
    return None


def _recurring(rows: Sequence[Txn], as_of: date) -> Recurring | None:
    once_a_day = [t for i, t in enumerate(rows) if i == 0 or t.txn_date != rows[i - 1].txn_date]
    cadences: tuple[Cadence, ...] = ("monthly", "weekly")
    for cadence in cadences:
        run, tail = priced_run(latest_run(once_a_day, cadence))
        if len(run) < MIN_CHARGES:
            continue
        median = lower_median([t.amount_paise for t in run[-tail:]])
        rise = price_rise(run, as_of) if tail == len(run) else _stepped_rise(run, tail, as_of)
        last = run[-1]
        latest = last.amount_paise
        if cadence == "monthly":
            usual_day = lower_median([t.txn_date.day for t in run])
            monthly = latest
            next_date = next_month_on(usual_day, last.txn_date)
        else:
            usual_day = lower_median([t.txn_date.isoweekday() for t in run])
            monthly = (latest * 52 + 6) // 12  # weekly cost x 52 / 12, rounded half up
            next_date = last.txn_date + timedelta(days=7)
        return Recurring(
            payee_key=last.payee_key,
            name=display_name(last),
            account=last.account,
            category=last.category,
            cadence=cadence,
            charges=len(run),
            first_date=run[0].txn_date,
            last_date=last.txn_date,
            median_paise=median,
            latest_paise=latest,
            monthly_paise=monthly,
            usual_day=usual_day,
            next_date=next_date,
            active=(as_of - last.txn_date).days <= ACTIVE_DAYS[cadence],
            price_rise=rise,
        )
    return None


def find_recurring(txns: Sequence[Txn], as_of: Mapping[str, date]) -> list[Recurring]:
    """Every payee whose latest debits repeat monthly or weekly at about the same amount."""
    by_payee: dict[tuple[str, str], list[Txn]] = defaultdict(list)
    for t in txns:
        if t.direction == "debit":
            by_payee[(t.account, t.payee_key)].append(t)
    found = []
    for (account, _), rows in by_payee.items():
        rows.sort(key=lambda t: (t.txn_date, t.id))
        item = _recurring(rows, as_of.get(account, rows[-1].txn_date))
        if item is not None:
            found.append(item)
    found.sort(key=lambda r: (-r.monthly_paise, r.name))
    return found


def subscriptions(items: Sequence[Recurring], loan_payees: Collection[str]) -> Subscriptions:
    """Active recurring payments that are subscriptions, not rent, loans, SIPs or cash."""
    active = tuple(
        r
        for r in items
        if r.active and r.category not in NOT_SUBSCRIPTIONS and r.payee_key not in loan_payees
    )
    return Subscriptions(
        active=active,
        monthly_total_paise=sum(r.monthly_paise for r in active),
        price_rises=sum(r.price_rise is not None for r in active),
    )
