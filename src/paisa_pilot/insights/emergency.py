"""Emergency cover: how many months of essentials the liquid balance would pay for."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from paisa_pilot.insights.coverage import AccountCoverage, covers
from paisa_pilot.insights.data import Txn, month_end, month_start, previous_months
from paisa_pilot.insights.spending import category_of, counts_as_spending
from paisa_pilot.storage.preferences import UserSettings

COVER_MONTHS = 3  # "the last three full months"


@dataclass(frozen=True)
class AccountBalance:
    account: str
    as_of: date  # the day this balance was true
    balance_paise: int


@dataclass(frozen=True)
class EmergencyCover:
    liquid_paise: int
    balances: tuple[AccountBalance, ...]
    no_balance: tuple[str, ...]  # liquid accounts with no balance on any statement
    months_used: tuple[date, ...]  # newest first
    essential_monthly_paise: int | None
    cover_months: Decimal | None  # one decimal place
    target_months: int
    below_target: bool | None
    as_of: date | None  # the oldest balance date
    stale: bool


def liquid_accounts(settings: UserSettings, known: Collection[str]) -> list[str]:
    """The accounts marked liquid that exist, or every known account when none do."""
    chosen = [a for a in settings.liquid_accounts if a in known]
    return sorted(chosen or known)


def full_months(
    coverage: Sequence[AccountCoverage], month: date, n: int = COVER_MONTHS
) -> tuple[date, ...]:
    """Of the n months before `month`, those that every account open by then covers fully.

    An account whose data stops before `month` (closed, or no longer uploaded) is left out,
    as spending leaves it out, so it can't switch the figure off for good.
    """
    current = [c for c in coverage if c.last_day >= month]
    result = []
    for start in previous_months(month, n):
        open_then = [c for c in current if c.first_day <= start]
        if open_then and all(covers(c, start, month_end(start)) for c in open_then):
            result.append(start)
    return tuple(result)


def emergency_cover(
    balances: Mapping[str, AccountBalance],
    no_balance: Sequence[str],
    txns: Sequence[Txn],
    coverage: Sequence[AccountCoverage],
    settings: UserSettings,
    month: date,
    today: date,
) -> EmergencyCover:
    liquid = liquid_accounts(settings, set(balances) | set(no_balance))
    counted = tuple(balances[a] for a in liquid if a in balances)
    missing = tuple(a for a in liquid if a not in balances)
    liquid_paise = sum(b.balance_paise for b in counted)
    as_of = min((b.as_of for b in counted), default=None)

    months = full_months(coverage, month)
    essentials = {c.value for c in settings.essential_categories}
    total = sum(
        t.amount_paise
        for t in txns
        if month_start(t.txn_date) in months
        and counts_as_spending(t, settings.count_card_payments)
        and category_of(t) in essentials
    )
    monthly = cover = below = None
    if months and total > 0:
        n = len(months)
        monthly = (2 * total + n) // (2 * n)  # rounded half up to the paise
    if monthly is not None and counted:  # no balance at all is no figure, not 0 months
        n = len(months)
        exact = Decimal(max(0, liquid_paise) * n) / Decimal(total)
        cover = exact.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        below = cover < settings.emergency_target_months

    return EmergencyCover(
        liquid_paise=liquid_paise,
        balances=counted,
        no_balance=missing,
        months_used=months,
        essential_monthly_paise=monthly,
        cover_months=cover,
        target_months=settings.emergency_target_months,
        below_target=below,
        as_of=as_of,
        stale=as_of is not None and (today - as_of).days > settings.stale_data_days,
    )
