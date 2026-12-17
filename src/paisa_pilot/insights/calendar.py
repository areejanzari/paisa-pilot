"""One month as a calendar: what was spent each day, and what is still expected."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from paisa_pilot.cardbills.status import BillStatus
from paisa_pilot.insights.data import Txn, month_end
from paisa_pilot.insights.recurring import Recurring
from paisa_pilot.insights.spending import counts_as_spending

SETTLED = {"paid_seen", "nothing_due"}  # bill statuses that need no payment


@dataclass(frozen=True)
class DayEvent:
    kind: Literal["card_bill", "salary", "regular"]
    label: str
    amount_paise: int | None  # None for an expected salary: its size is not known
    expected: bool  # False once it has happened


@dataclass(frozen=True)
class CalendarDay:
    day: date
    spent_paise: int | None  # None after the data ends
    payments: int
    events: tuple[DayEvent, ...]


@dataclass(frozen=True)
class MonthCalendar:
    month: date
    data_to: date
    today: date
    complete: bool  # data_to reaches the month's last day
    spent_paise: int
    days: tuple[CalendarDay, ...]


def month_calendar(
    txns: Sequence[Txn],
    month: date,
    data_to: date,
    today: date,
    count_card_payments: bool,
    bills: Sequence[BillStatus],
    recurring: Sequence[Recurring],
    salary_date: date | None,
) -> MonthCalendar:
    """`txns` already have IOUs applied."""
    last = month_end(month)
    spent: dict[date, int] = defaultdict(int)
    payments: dict[date, int] = defaultdict(int)
    events: dict[date, list[DayEvent]] = defaultdict(list)
    for t in txns:
        if not month <= t.txn_date <= last:
            continue
        if t.direction == "credit" and t.category == "salary":
            events[t.txn_date].append(DayEvent("salary", "Salary", t.amount_paise, False))
        if counts_as_spending(t, count_card_payments):
            spent[t.txn_date] += t.amount_paise
            payments[t.txn_date] += 1
    if salary_date is not None and month <= salary_date <= last and salary_date > data_to:
        events[salary_date].append(DayEvent("salary", "Salary", None, True))
    for b in bills:
        if month <= b.due_date <= last and b.status not in SETTLED:
            label = f"{b.issuer} ••{b.last4}"
            events[b.due_date].append(DayEvent("card_bill", label, b.total_paise, True))
    for r in recurring:
        if r.active and month <= r.next_date <= last and r.next_date > data_to:
            if r.category != "salary":
                events[r.next_date].append(DayEvent("regular", r.name, r.median_paise, True))
    days = []
    for offset in range(last.day):
        d = month + timedelta(days=offset)
        has_data = d <= data_to
        days.append(
            CalendarDay(
                d,
                spent[d] if has_data else None,
                payments[d] if has_data else 0,
                tuple(events[d]),
            )
        )
    return MonthCalendar(
        month=month,
        data_to=data_to,
        today=today,
        complete=data_to >= last,
        spent_paise=sum(d.spent_paise or 0 for d in days),
        days=tuple(days),
    )
