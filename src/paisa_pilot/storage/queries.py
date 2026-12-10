"""Reading stored transactions. Every function is read-only."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.postgresql import distinct_on

from paisa_pilot.storage.schema import transactions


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
                transactions.c.account, transactions.c.txn_date.desc(), transactions.c.id.desc()
            )
        ).all()
    )
    return [
        AccountSummary(account, count, first, last, latest.get(account))
        for account, count, first, last in totals
    ]


def get_transactions(
    conn: Connection, account: str, start: date, end: date, limit: int
) -> list[StoredTransaction]:
    """One account's transactions between two dates (inclusive), oldest first."""
    rows = conn.execute(
        select(
            transactions.c.txn_date,
            transactions.c.direction,
            transactions.c.amount_paise,
            transactions.c.balance_paise,
            transactions.c.narration,
        )
        .where(
            transactions.c.account == account,
            transactions.c.txn_date.between(start, end),
        )
        .order_by(transactions.c.txn_date, transactions.c.id)
        .limit(limit)
    ).all()
    return [StoredTransaction(*row) for row in rows]
