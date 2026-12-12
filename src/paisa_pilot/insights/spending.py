"""This month's spending: usual level, pace, budgets and whether a nudge is due.

Everything uses the as-of date (the latest transaction of each account), never today,
except freshness: a nudge only fires while the data is recent.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.coverage import AccountCoverage, Gap, covers, gaps_overlapping
from paisa_pilot.insights.data import Txn, month_end, month_start, previous_months
from paisa_pilot.storage.preferences import UserSettings

OWED_TO_ME = "owed_to_me"  # money lent or paid back, marked by the owner; never stored
NOT_SPENDING = frozenset({Category.SELF_TRANSFER, Category.INVESTMENT, OWED_TO_ME})
UNCATEGORISED = "uncategorised"
NUDGE_AFTER_DAY = 10
USUAL_MONTHS = 3


@dataclass(frozen=True)
class MonthWindow:
    month: date  # first day
    data_to: date  # last day with data for every account counted
    complete: bool  # data_to is the month's last day
    accounts: tuple[str, ...]  # counted
    behind: tuple[str, ...]  # data ends before the month starts; left out


@dataclass(frozen=True)
class CategoryLine:
    category: str
    spent_paise: int
    pace_paise: int | None  # None once the month is complete
    usual_paise: int | None  # None without three full months of history
    budget_paise: int | None
    budget_left_paise: int | None
    above_usual: bool | None
    over_budget: bool | None
    nudge_ready: bool


@dataclass(frozen=True)
class SpendingMonth:
    month: date
    data_to: date
    complete: bool
    fresh: bool  # data_to is within the stale-data days of today
    accounts: tuple[str, ...]
    behind: tuple[str, ...]
    spent_paise: int
    card_bills_paid_paise: int  # shown on its own; in spent_paise only when the setting is on
    has_usual: bool
    lines: tuple[CategoryLine, ...]
    gaps: tuple[Gap, ...]


def counts_as_spending(t: Txn, count_card_payments: bool) -> bool:
    if t.direction != "debit" or t.category in NOT_SPENDING:
        return False
    return count_card_payments or t.category != Category.CARD_PAYMENT


def category_of(t: Txn) -> str:
    return t.category or UNCATEGORISED


def month_window(
    txns: Sequence[Txn],
    liquid: Sequence[str],
    month: date | None = None,
    covered_to: Mapping[str, date] | None = None,
) -> MonthWindow | None:
    """Which month to show, up to which day, and which accounts are counted.

    An account's as-of date is its last transaction, or the end of its last statement when
    that is later: a quiet account with a statement up to the 20th has data to the 20th.
    """
    as_of: dict[str, date] = {}
    for t in txns:
        as_of[t.account] = max(as_of.get(t.account, t.txn_date), t.txn_date)
    for account, last_day in (covered_to or {}).items():
        if account in as_of:
            as_of[account] = max(as_of[account], last_day)
    if not as_of:
        return None
    if month is None:
        chosen = [a for a in liquid if a in as_of] or list(as_of)
        month = month_start(max(as_of[a] for a in chosen))
    accounts = tuple(sorted(a for a in as_of if as_of[a] >= month))
    if not accounts:
        return None
    behind = tuple(sorted(a for a in as_of if as_of[a] < month))
    last = month_end(month)
    data_to = min(last, *(as_of[a] for a in accounts))
    return MonthWindow(month, data_to, data_to == last, accounts, behind)


def covered_to(coverage: Iterable[AccountCoverage]) -> dict[str, date]:
    return {c.account: c.last_day for c in coverage}


def usual_levels(
    txns: Iterable[Txn], months: Sequence[date], count_card_payments: bool
) -> dict[str, int]:
    """Median monthly spending per category over the given months (0 for a month with none)."""
    starts = set(months)
    totals: dict[str, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    for t in txns:
        start = month_start(t.txn_date)
        if (
            start in starts
            and counts_as_spending(t, count_card_payments)
            and t.category != Category.CARD_PAYMENT
        ):
            totals[category_of(t)][start] += t.amount_paise
    result = {}
    for category, by_month in totals.items():
        values = sorted(by_month.get(m, 0) for m in months)
        result[category] = values[(len(values) - 1) // 2]  # lower middle keeps whole paise
    return result


def usual_for(
    txns: Iterable[Txn],
    window: MonthWindow,
    coverage: Sequence[AccountCoverage],
    count_card_payments: bool,
) -> dict[str, int] | None:
    """Usual levels from the accounts that existed 3 months ago, or None.

    Those accounts must have statements for every day of the 3 months. An account opened
    since then is left out of the usual level instead of switching it off for everyone.
    """
    months = previous_months(window.month, USUAL_MONTHS)
    by_account = {c.account: c for c in coverage}
    older = [
        by_account[a]
        for a in window.accounts
        if a in by_account and by_account[a].first_day <= months[-1]
    ]
    if not older or not all(covers(c, m, month_end(m)) for c in older for m in months):
        return None
    names = {c.account for c in older}
    rows = (t for t in txns if t.account in names)
    return usual_levels(rows, months, count_card_payments)


def pace(spent_paise: int, data_to: date) -> int:
    """Spent so far / days elapsed x days in the month, rounded half up."""
    days, elapsed = month_end(data_to).day, data_to.day
    return (spent_paise * days * 2 + elapsed) // (2 * elapsed)


def beats(figure: int, reference: int, threshold_pct: int) -> bool:
    return figure * 100 > reference * (100 + threshold_pct)


def spending_month(
    txns: Sequence[Txn],
    coverage: Sequence[AccountCoverage],
    settings: UserSettings,
    budgets: Mapping[Category, int],
    today: date,
) -> SpendingMonth | None:
    window = month_window(txns, settings.liquid_accounts, covered_to=covered_to(coverage))
    if window is None:
        return None
    count_cards = settings.count_card_payments
    rows = [
        t
        for t in txns
        if t.account in window.accounts and window.month <= t.txn_date <= window.data_to
    ]
    card_bills = sum(
        t.amount_paise
        for t in rows
        if t.direction == "debit" and t.category == Category.CARD_PAYMENT
    )
    spent_total = sum(t.amount_paise for t in rows if counts_as_spending(t, count_cards))

    by_category: dict[str, int] = defaultdict(int)
    for t in rows:
        if counts_as_spending(t, count_cards) and t.category != Category.CARD_PAYMENT:
            by_category[category_of(t)] += t.amount_paise

    not_lines = NOT_SPENDING | {Category.CARD_PAYMENT}
    budget_of = {c.value: paise for c, paise in budgets.items() if c not in not_lines}
    usual = usual_for(txns, window, coverage, count_cards)
    threshold = settings.nudge_threshold_pct
    nudge_categories = {c.value for c in settings.nudge_categories}
    fresh = (today - window.data_to).days <= settings.stale_data_days
    nudge_possible = not window.complete and window.data_to.day > NUDGE_AFTER_DAY and fresh

    lines = []
    for category in set(by_category) | set(budget_of):
        spent = by_category.get(category, 0)
        projected = None if window.complete else pace(spent, window.data_to)
        figure = spent if projected is None else projected
        usual_paise = None if usual is None else usual.get(category, 0)
        budget = budget_of.get(category)
        reference = budget if budget is not None else usual_paise
        lines.append(
            CategoryLine(
                category=category,
                spent_paise=spent,
                pace_paise=projected,
                usual_paise=usual_paise,
                budget_paise=budget,
                budget_left_paise=None if budget is None else budget - spent,
                above_usual=None if usual_paise is None else beats(figure, usual_paise, threshold),
                over_budget=None if budget is None else figure > budget,
                nudge_ready=(
                    nudge_possible
                    and category in nudge_categories
                    and bool(reference)
                    and beats(figure, reference, threshold)
                ),
            )
        )
    lines.sort(key=lambda item: (-item.spent_paise, item.category))

    counted = [c for c in coverage if c.account in window.accounts]
    return SpendingMonth(
        month=window.month,
        data_to=window.data_to,
        complete=window.complete,
        fresh=fresh,
        accounts=window.accounts,
        behind=window.behind,
        spent_paise=spent_total,
        card_bills_paid_paise=card_bills,
        has_usual=usual is not None,
        lines=tuple(lines),
        gaps=tuple(gaps_overlapping(counted, window.month, window.data_to)),
    )
