"""The plain rows every insight is computed from, and small date helpers."""

import calendar
from dataclasses import dataclass
from datetime import date

from paisa_pilot.categoriser import payee_key

# Words that name the payment channel, not the payee: 'UPI/DR/<ref>/SWIGGY' is SWIGGY.
CHANNEL_WORDS = {"UPI", "DR", "CR", "NEFT", "IMPS", "RTGS", "ACH", "BBPS", "POS", "BILLDESK"}


@dataclass(frozen=True)
class Txn:
    id: int
    account: str
    txn_date: date
    direction: str  # 'debit' or 'credit'
    amount_paise: int
    narration: str
    category: str | None
    payee_name: str | None = None  # from payee_names; None when no name is stored

    @property
    def payee_key(self) -> str:
        return payee_key(self.narration, self.direction)


@dataclass(frozen=True)
class Period:
    """The days one statement covers."""

    account: str
    start: date
    end: date


def month_start(d: date) -> date:
    return d.replace(day=1)


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def previous_months(month: date, n: int) -> list[date]:
    """The first days of the n months before `month`, newest first."""
    months = []
    year, number = month.year, month.month
    for _ in range(n):
        year, number = (year - 1, 12) if number == 1 else (year, number - 1)
        months.append(date(year, number, 1))
    return months


def merchant_label(narration: str, direction: str) -> str:
    """A readable payee name: 'UPI/DR/123456789012/SWIGGY' -> 'SWIGGY'."""
    words = payee_key(narration, direction).split(":", 1)[1].split()
    rest = list(words)
    while rest and rest[0] in CHANNEL_WORDS:
        rest.pop(0)
    return " ".join(rest or words)


def display_name(t: Txn) -> str:
    """The stored shop name, or one cleaned from the narration when there is none."""
    return t.payee_name or merchant_label(t.narration, t.direction)
