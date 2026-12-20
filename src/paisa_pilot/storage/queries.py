"""Reading stored transactions. Every function is read-only."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.postgresql import distinct_on

from paisa_pilot.insights.emergency import AccountBalance
from paisa_pilot.storage.schema import statements, transactions


@dataclass(frozen=True)
class AccountSummary:
    account: str
    transactions: int
    first_date: date
    last_date: date
    latest_balance_paise: int | None


@dataclass(frozen=True)
class StoredTransaction:
    txn_date: date
    direction: str
    amount_paise: int
    balance_paise: int | None
    narration: str
    category: str | None


@dataclass(frozen=True)
class CategoryTotal:
    category: str  # 'uncategorised' for rows the categoriser has not filled yet
    direction: str
    transactions: int
    total_paise: int


def list_accounts(conn: Connection) -> list[AccountSummary]:
    """Every account label with its transaction count, date range and latest balance."""
    totals = conn.execute(
        select(
            transactions.c.account,
            func.count(),
            func.min(transactions.c.txn_date),
            func.max(transactions.c.txn_date),
        )
        .group_by(transactions.c.account)
        .order_by(transactions.c.account)
    ).all()

    # The latest printed balance per account: the newest row that has one. Rows of
    # one day keep their statement order through id.
    latest = dict(
        conn.execute(
            select(transactions.c.account, transactions.c.balance_paise)
            .where(transactions.c.balance_paise.is_not(None))
            .ext(distinct_on(transactions.c.account))
            .order_by(
                transactions.c.account,
                transactions.c.txn_date.desc(),
                transactions.c.id.desc(),
            )
        ).all()
    )
    return [
        AccountSummary(account, count, first, last, latest.get(account))
        for account, count, first, last in totals
    ]


UNCATEGORISED = "uncategorised"  # the name tools use for rows with no category yet


def _like_text(text: str) -> str:
    """`text` for a LIKE pattern, its own % and _ matched as themselves."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def get_transactions(
    conn: Connection,
    account: str,
    start: date,
    end: date,
    limit: int,
    search: str | None = None,
    category: str | None = None,
) -> list[StoredTransaction]:
    """One account's transactions between two dates (inclusive), oldest first. `search`
    keeps rows whose narration holds it (any case); `category` keeps one category, and
    'uncategorised' keeps rows not categorised yet."""
    filters = [
        transactions.c.account == account,
        transactions.c.txn_date.between(start, end),
    ]
    search = (search or "").strip()
    if search:
        filters.append(transactions.c.narration.ilike(f"%{_like_text(search)}%", escape="\\"))
    if category == UNCATEGORISED:
        filters.append(transactions.c.category.is_(None))
    elif category:
        filters.append(transactions.c.category == category)
    rows = conn.execute(
        select(
            transactions.c.txn_date,
            transactions.c.direction,
            transactions.c.amount_paise,
            transactions.c.balance_paise,
            transactions.c.narration,
            transactions.c.category,
        )
        .where(*filters)
        .order_by(transactions.c.txn_date, transactions.c.id)
        .limit(limit)
    ).all()
    return [StoredTransaction(*row) for row in rows]


def totals_by_category(
    conn: Connection, start: date, end: date, account: str | None = None
) -> list[CategoryTotal]:
    """Count and total per category and direction between two dates (inclusive).

    Added up by the database in whole paise, so the totals are exact. Every account is
    included unless one is given. Largest totals first within each direction.
    """
    category = func.coalesce(transactions.c.category, "uncategorised")
    total = func.sum(transactions.c.amount_paise)
    query = (
        select(category, transactions.c.direction, func.count(), total)
        .where(transactions.c.txn_date.between(start, end))
        .group_by(category, transactions.c.direction)
        .order_by(transactions.c.direction, total.desc(), category)
    )
    if account is not None:
        query = query.where(transactions.c.account == account)
    return [
        CategoryTotal(name, direction, count, int(paise))
        for name, direction, count, paise in conn.execute(query)
    ]


def latest_balances(conn: Connection) -> tuple[dict[str, AccountBalance], list[str]]:
    """Each account's latest known balance, and the accounts that have none.

    The later of the newest statement closing balance (true at the period end) and the newest
    transaction's printed balance. On the same day the statement wins.
    """
    s, t = statements.c, transactions.c
    closing = conn.execute(
        select(s.account, s.period_end, s.closing_balance_paise)
        .where(s.closing_balance_paise.is_not(None), s.period_end.is_not(None))
        .ext(distinct_on(s.account))
        .order_by(s.account, s.period_end.desc(), s.id.desc())
    ).all()
    rows = conn.execute(
        select(t.account, t.txn_date, t.balance_paise)
        .where(t.balance_paise.is_not(None))
        .ext(distinct_on(t.account))
        .order_by(t.account, t.txn_date.desc(), t.id.desc())
    ).all()
    found: dict[str, AccountBalance] = {}
    for account, day, paise in rows:
        found[account] = AccountBalance(account, day, paise)
    for account, day, paise in closing:
        if account not in found or day >= found[account].as_of:
            found[account] = AccountBalance(account, day, paise)
    known = set(conn.execute(select(t.account).distinct()).scalars())
    known |= set(conn.execute(select(s.account).distinct()).scalars())
    return found, sorted(known - set(found))
