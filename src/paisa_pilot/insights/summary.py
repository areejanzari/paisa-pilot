"""One month on a page: where the money went, needs vs wants, big spends, small leaks."""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.coverage import AccountCoverage, Gap, gaps_overlapping
from paisa_pilot.insights.data import Txn, display_name
from paisa_pilot.insights.spending import (
    OWED_TO_ME,
    category_of,
    counts_as_spending,
    covered_to,
    month_window,
    usual_for,
)
from paisa_pilot.storage.preferences import UserSettings

# Money moved, returned or paid back is not income.
NOT_INCOME = frozenset(
    {
        Category.SELF_TRANSFER,
        Category.REFUND,
        Category.PERSON_TRANSFER,
        Category.INVESTMENT,
        OWED_TO_ME,
    }
)
TOP_MERCHANTS = 10
BIGGEST = 5


@dataclass(frozen=True)
class SummaryLine:
    category: str
    transactions: int
    total_paise: int
    counted: bool  # counts as spending
    usual_paise: int | None
    budget_paise: int | None


@dataclass(frozen=True)
class MerchantLine:
    merchant: str
    transactions: int
    total_paise: int


@dataclass(frozen=True)
class BigDebit:
    txn_date: date
    merchant: str
    category: str
    amount_paise: int


@dataclass(frozen=True)
class SmallLeaks:
    limit_paise: int  # purchases under this
    transactions: int
    total_paise: int
    share_pct: int  # flagged above this share of the month's spending
    flagged: bool


@dataclass(frozen=True)
class MonthlySummary:
    month: date
    data_to: date
    complete: bool
    accounts: tuple[str, ...]  # counted
    behind: tuple[str, ...]  # data ends before the month starts; left out
    debits_paise: int  # every debit: the lines add up to exactly this
    income_paise: int
    spending_paise: int
    card_bills_paid_paise: int
    needs_paise: int
    wants_paise: int
    recurring_paise: int  # spending on payments that repeat (subscriptions, rent, EMIs)
    one_off_paise: int  # the rest: recurring + one_off == spending
    savings_rate_pct: Decimal | None  # one decimal place; None without income
    lines: tuple[SummaryLine, ...]
    merchants: tuple[MerchantLine, ...]
    biggest: tuple[BigDebit, ...]
    small_leaks: SmallLeaks
    gaps: tuple[Gap, ...]


def savings_rate(income: int, spending: int) -> Decimal | None:
    if income == 0:
        return None
    rate = Decimal((income - spending) * 100) / Decimal(income)
    return rate.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def monthly_summary(
    txns: Sequence[Txn],
    month: date,
    coverage: Sequence[AccountCoverage],
    settings: UserSettings,
    budgets: Mapping[Category, int],
    recurring: Collection[tuple[str, str]] = (),
) -> MonthlySummary | None:
    """`recurring` holds (account, payee_key) pairs of payments found to repeat."""
    window = month_window(txns, settings.liquid_accounts, month, covered_to(coverage))
    if window is None:
        return None
    rows = [
        t
        for t in txns
        if t.account in window.accounts and window.month <= t.txn_date <= window.data_to
    ]
    if not rows:
        return None
    count_cards = settings.count_card_payments
    debits = [t for t in rows if t.direction == "debit"]
    spent = [t for t in debits if counts_as_spending(t, count_cards)]
    usual = usual_for(txns, window, coverage, count_cards)
    budget_of = {c.value: paise for c, paise in budgets.items()}
    essentials = {c.value for c in settings.essential_categories}

    count: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)
    for t in debits:
        count[category_of(t)] += 1
        total[category_of(t)] += t.amount_paise
    counted = {category_of(t) for t in spent}
    lines = []
    for category in sorted(total, key=lambda c: (-total[c], c)):
        is_line = category in counted and category != Category.CARD_PAYMENT
        lines.append(
            SummaryLine(
                category=category,
                transactions=count[category],
                total_paise=total[category],
                counted=category in counted,
                usual_paise=usual.get(category, 0) if is_line and usual is not None else None,
                budget_paise=budget_of.get(category) if is_line else None,
            )
        )

    card_bills = total.get(Category.CARD_PAYMENT.value, 0)
    spending = sum(t.amount_paise for t in spent)
    needs = sum(t.amount_paise for t in spent if category_of(t) in essentials)
    wants = sum(
        t.amount_paise
        for t in spent
        if category_of(t) not in essentials and t.category != Category.CARD_PAYMENT
    )
    repeats = set(recurring)
    recurring_total = sum(t.amount_paise for t in spent if (t.account, t.payee_key) in repeats)
    income = sum(
        t.amount_paise for t in rows if t.direction == "credit" and t.category not in NOT_INCOME
    )

    by_merchant_count: dict[str, int] = defaultdict(int)
    by_merchant_total: dict[str, int] = defaultdict(int)
    for t in spent:
        name = display_name(t)
        by_merchant_count[name] += 1
        by_merchant_total[name] += t.amount_paise
    top = sorted(by_merchant_total, key=lambda m: (-by_merchant_total[m], m))[:TOP_MERCHANTS]
    biggest = sorted(spent, key=lambda t: (-t.amount_paise, t.txn_date, t.id))[:BIGGEST]

    small = [t for t in spent if t.amount_paise < settings.small_purchase_limit_paise]
    small_total = sum(t.amount_paise for t in small)
    share = settings.small_leak_share_pct

    return MonthlySummary(
        month=window.month,
        data_to=window.data_to,
        complete=window.complete,
        accounts=window.accounts,
        behind=window.behind,
        debits_paise=sum(t.amount_paise for t in debits),
        income_paise=income,
        spending_paise=spending,
        card_bills_paid_paise=card_bills,
        needs_paise=needs,
        wants_paise=wants,
        recurring_paise=recurring_total,
        one_off_paise=spending - recurring_total,
        savings_rate_pct=savings_rate(income, spending),
        lines=tuple(lines),
        merchants=tuple(MerchantLine(m, by_merchant_count[m], by_merchant_total[m]) for m in top),
        biggest=tuple(
            BigDebit(t.txn_date, display_name(t), category_of(t), t.amount_paise) for t in biggest
        ),
        small_leaks=SmallLeaks(
            limit_paise=settings.small_purchase_limit_paise,
            transactions=len(small),
            total_paise=small_total,
            share_pct=share,
            flagged=small_total * 100 > spending * share,
        ),
        gaps=tuple(
            gaps_overlapping(
                [c for c in coverage if c.account in window.accounts],
                window.month,
                window.data_to,
            )
        ),
    )
