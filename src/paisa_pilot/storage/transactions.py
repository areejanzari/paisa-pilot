from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection, func, select, update

from paisa_pilot.categoriser import CREDIT_ONLY, Category, payee_key
from paisa_pilot.storage.payees import load_names
from paisa_pilot.storage.schema import transactions


@dataclass(frozen=True)
class TxnFilter:
    month: date | None = None  # any day in the month
    day: date | None = None
    account: str | None = None
    category: str | None = None
    text: str | None = None
    under_paise: int | None = None
    direction: str | None = None


@dataclass(frozen=True)
class TxnRow:
    id: int
    txn_date: date
    account: str
    direction: str
    amount_paise: int
    narration: str
    payee_name: str | None
    category: str | None
    category_source: str | None


@dataclass(frozen=True)
class TxnPage:
    rows: tuple[TxnRow, ...]
    total: int
    page: int
    page_size: int


class CategoryRefused(ValueError):
    """A category that cannot go on this payment."""


def month_end(first_day: date) -> date:
    return date(first_day.year + first_day.month // 12, first_day.month % 12 + 1, 1)


def conditions(f: TxnFilter) -> list:
    t = transactions.c
    found = []
    if f.month is not None:
        first = f.month.replace(day=1)
        found += [t.txn_date >= first, t.txn_date < month_end(first)]
    if f.day is not None:
        found.append(t.txn_date == f.day)
    if f.account is not None:
        found.append(t.account == f.account)
    if f.category is not None:
        found.append(t.category == f.category)
    if f.under_paise is not None:
        # Small purchases: money going out only, so a small refund or interest is left out.
        found += [t.direction == "debit", t.amount_paise < f.under_paise]
    if f.direction is not None:
        found.append(t.direction == f.direction)
    return found


def list_transactions(
    conn: Connection, f: TxnFilter, page: int = 1, page_size: int = 50
) -> TxnPage:
    t = transactions.c
    columns = (
        t.id,
        t.txn_date,
        t.account,
        t.direction,
        t.amount_paise,
        t.narration,
        t.category,
        t.category_source,
    )
    query = select(*columns).where(*conditions(f)).order_by(t.txn_date.desc(), t.id.desc())
    names = load_names(conn)
    needle = f.text.strip().lower() if f.text else None
    offset = (page - 1) * page_size
    if needle:
        # The payee key is worked out in Python, so the text is matched here, then paged.
        rows = [
            TxnRow(*row[:6], names.get(payee_key(row.narration, row.direction)), *row[6:])
            for row in conn.execute(query)
        ]
        rows = [
            r
            for r in rows
            if needle in r.narration.lower() or needle in (r.payee_name or "").lower()
        ]
        return TxnPage(tuple(rows[offset : offset + page_size]), len(rows), page, page_size)
    total = conn.execute(
        select(func.count()).select_from(transactions).where(*conditions(f))
    ).scalar_one()
    rows = [
        TxnRow(*row[:6], names.get(payee_key(row.narration, row.direction)), *row[6:])
        for row in conn.execute(query.limit(page_size).offset(offset))
    ]
    return TxnPage(tuple(rows), total, page, page_size)


def set_category(conn: Connection, txn_id: int, category: Category, same_payee: bool) -> int | None:
    """Label a payment as the user. None if there is no such payment, else how many changed."""
    t = transactions.c
    row = conn.execute(select(t.narration, t.direction).where(t.id == txn_id)).first()
    if row is None:
        return None
    if row.direction == "debit" and category in CREDIT_ONLY:
        raise CategoryRefused("That category is only for money coming in.")
    ids = [txn_id]
    if same_payee:
        key = payee_key(row.narration, row.direction)
        ids = [
            r.id
            for r in conn.execute(select(t.id, t.narration).where(t.direction == row.direction))
            if payee_key(r.narration, row.direction) == key
        ]
    result = conn.execute(
        update(transactions)
        .where(t.id.in_(ids))
        .values(category=category.value, category_source="user")
    )
    return result.rowcount
