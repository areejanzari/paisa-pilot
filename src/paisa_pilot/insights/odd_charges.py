"""Charges worth a second look: a double charge, a new bank fee, fees above usual, a big one."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.data import Txn, display_name, month_start, previous_months
from paisa_pilot.insights.recurring import lower_median

Kind = Literal["duplicate", "new_fee", "charges_above_usual", "large"]
DUPLICATE_DAYS = 2
NEW_FEE_HISTORY_DAYS = 90
USUAL_MONTHS = 3
LARGE_TIMES = 3
LARGE_HISTORY = 3
CHARGES_NAME = "Bank charges"


@dataclass(frozen=True)
class OddCharge:
    key: str  # stable text, stored when the alert is dismissed
    kind: Kind
    account: str
    txn_date: date
    name: str
    amount_paise: int
    reference_paise: int | None  # first charge, usual level or payee median
    txn_id: int | None


def odd_charges(
    txns: Sequence[Txn], since: date, dismissed: Collection[str] = ()
) -> list[OddCharge]:
    """Alerts for debits on or after `since`, judged against every row given."""
    first_day: dict[str, date] = {}
    for t in txns:
        first_day[t.account] = min(first_day.get(t.account, t.txn_date), t.txn_date)
    debits = sorted((t for t in txns if t.direction == "debit"), key=lambda t: (t.txn_date, t.id))

    alerts: list[OddCharge] = []
    by_payee: dict[tuple[str, str], list[Txn]] = defaultdict(list)
    for t in debits:
        earlier = by_payee[(t.account, t.payee_key)]
        if t.txn_date >= since:
            alerts += _alerts_for(t, earlier, first_day[t.account])
        earlier.append(t)
    alerts += _charges_above_usual(debits, since, first_day)

    alerts = [a for a in alerts if a.key not in dismissed]
    alerts.sort(key=lambda a: (a.txn_date, a.kind), reverse=True)
    return alerts


def _alerts_for(t: Txn, earlier: list[Txn], first_day: date) -> list[OddCharge]:
    def alert(kind: Kind, reference: int | None) -> OddCharge:
        return OddCharge(
            f"{kind}:{t.id}",
            kind,
            t.account,
            t.txn_date,
            display_name(t),
            t.amount_paise,
            reference,
            t.id,
        )

    found = []
    twin = next(
        (
            e
            for e in reversed(earlier)
            if e.amount_paise == t.amount_paise and (t.txn_date - e.txn_date).days <= DUPLICATE_DAYS
        ),
        None,
    )
    if twin is not None:
        found.append(alert("duplicate", twin.amount_paise))
    if (
        t.category == Category.CHARGES
        and not earlier
        and (t.txn_date - first_day).days >= NEW_FEE_HISTORY_DAYS
    ):
        found.append(alert("new_fee", None))
    if len(earlier) >= LARGE_HISTORY:
        median = lower_median([e.amount_paise for e in earlier])
        if t.amount_paise > LARGE_TIMES * median:
            found.append(alert("large", median))
    return found


def _charges_above_usual(
    debits: Sequence[Txn], since: date, first_day: dict[str, date]
) -> list[OddCharge]:
    totals: dict[tuple[str, date], int] = defaultdict(int)
    last_charge: dict[tuple[str, date], date] = {}
    for t in debits:
        if t.category == Category.CHARGES:
            month = (t.account, month_start(t.txn_date))
            totals[month] += t.amount_paise
            last_charge[month] = t.txn_date

    alerts = []
    for (account, month), total in totals.items():
        if month < month_start(since):
            continue
        earlier = previous_months(month, USUAL_MONTHS)
        if first_day[account] > earlier[-1]:
            continue  # not enough history to know what is usual
        usual = lower_median([totals.get((account, m), 0) for m in earlier])
        # A usual of zero means fees are rare (quarterly, yearly); new ones are 'new_fee'.
        if usual > 0 and total > usual:
            alerts.append(
                OddCharge(
                    f"charges:{account}:{month:%Y-%m}",
                    "charges_above_usual",
                    account,
                    last_charge[(account, month)],
                    CHARGES_NAME,
                    total,
                    usual,
                    None,
                )
            )
    return alerts
