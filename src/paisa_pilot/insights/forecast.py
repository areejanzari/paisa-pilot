"""Cash-flow forecast: what is left in the liquid accounts on the day before the next salary."""

import calendar
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.data import Txn
from paisa_pilot.insights.emergency import AccountBalance, liquid_accounts
from paisa_pilot.insights.recurring import Recurring, lower_median, next_month_on
from paisa_pilot.storage.preferences import UserSettings


@dataclass(frozen=True)
class CardBillDue:
    """A credit card bill. Module 6 fills these in from the bill emails."""

    card: str
    due_date: date
    total_paise: int
    paid_seen: bool


@dataclass(frozen=True)
class ExpectedDebit:
    name: str
    account: str
    category: str | None
    due_date: date
    amount_paise: int  # the payment's median
    overdue: bool  # its date has passed, and it hasn't shown up in the statement yet


@dataclass(frozen=True)
class Forecast:
    as_of: date | None  # the oldest liquid balance date; None when no account has a balance
    salary_date: date | None
    salary_day_source: str | None  # 'settings' or 'history'
    balance_paise: int
    balances: tuple[AccountBalance, ...]
    no_balance: tuple[str, ...]
    expected: tuple[ExpectedDebit, ...]
    expected_paise: int
    card_bills: tuple[CardBillDue, ...]
    card_bills_paise: int
    card_bills_tracked: bool  # False until card bills are read (Module 6)
    forecast_paise: int | None
    stale: bool
    days_old: int | None


def salary_day_from_history(txns: Sequence[Txn]) -> int | None:
    days = [t.txn_date.day for t in txns if t.direction == "credit" and t.category == "salary"]
    return lower_median(days) if days else None


def next_salary_date(day: int, after: date) -> date:
    """The first date strictly after `after` on that day of the month (or the month's end)."""
    last = calendar.monthrange(after.year, after.month)[1]
    this_month = after.replace(day=min(day, last))
    return this_month if this_month > after else next_month_on(day, after)


def expected_debits(
    items: Sequence[Recurring],
    accounts: Collection[str],
    as_of: Mapping[str, date],
    before: date,
) -> list[ExpectedDebit]:
    """Every date each active repeating debit is due from its next date until `before`.

    Card payments are left out: card bills come in separately, from the bills themselves.
    """
    result = []
    for r in items:
        if not r.active or r.account not in accounts or r.category == Category.CARD_PAYMENT:
            continue
        day = r.next_date
        while day < before:
            overdue = day <= as_of.get(r.account, day)
            result.append(
                ExpectedDebit(r.name, r.account, r.category, day, r.median_paise, overdue)
            )
            if r.cadence == "weekly":
                day += timedelta(days=7)
            else:
                day = next_month_on(r.usual_day, day)
    result.sort(key=lambda e: (e.due_date, e.name))
    return result


def forecast(
    balances: Mapping[str, AccountBalance],
    no_balance: Sequence[str],
    txns: Sequence[Txn],
    items: Sequence[Recurring],
    settings: UserSettings,
    today: date,
    card_bills: Sequence[CardBillDue] = (),
    card_bills_tracked: bool = False,
) -> Forecast:
    liquid = liquid_accounts(settings, set(balances) | set(no_balance))
    counted = tuple(balances[a] for a in liquid if a in balances)
    missing = tuple(a for a in liquid if a not in balances)
    balance = sum(b.balance_paise for b in counted)
    as_of = min((b.as_of for b in counted), default=None)
    newest = max((b.as_of for b in counted), default=None)

    if settings.salary_day is not None:
        day, source = settings.salary_day, "settings"
    else:
        day, source = salary_day_from_history(txns), "history"

    expected: list[ExpectedDebit] = []
    bills: list[CardBillDue] = []
    salary_date = result = None
    if day is not None and newest is not None:
        # After the newest balance: a salary already in one account's balance isn't added again.
        salary_date = next_salary_date(day, newest)
        dates = {b.account: b.as_of for b in counted}
        expected = expected_debits(items, set(dates), dates, salary_date)
        bills = [b for b in card_bills if not b.paid_seen and b.due_date < salary_date]
    else:
        day = source = None
    expected_paise = sum(e.amount_paise for e in expected)
    bills_paise = sum(b.total_paise for b in bills)
    if salary_date is not None:
        result = balance - expected_paise - bills_paise

    days_old = None if as_of is None else (today - as_of).days
    return Forecast(
        as_of=as_of,
        salary_date=salary_date,
        salary_day_source=source,
        balance_paise=balance,
        balances=counted,
        no_balance=missing,
        expected=tuple(expected),
        expected_paise=expected_paise,
        card_bills=tuple(bills),
        card_bills_paise=bills_paise,
        card_bills_tracked=card_bills_tracked,
        forecast_paise=result,
        stale=days_old is not None and days_old > settings.stale_data_days,
        days_old=days_old,
    )
