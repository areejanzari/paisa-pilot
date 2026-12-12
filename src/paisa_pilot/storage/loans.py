"""Loans the owner has confirmed, and the odd-charge alerts they dismissed."""

from datetime import date

from sqlalchemy import Connection, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.insights.loans import LoanTerms
from paisa_pilot.storage.schema import dismissed_alerts, loans

COLUMNS = [
    loans.c.id,
    loans.c.payee_key,
    loans.c.lender,
    loans.c.kind,
    loans.c.purpose,
    loans.c.rate_bps,
    loans.c.outstanding_paise,
    loans.c.remaining_months,
    loans.c.emi_paise,
    loans.c.as_of,
]


def list_loans(conn: Connection) -> list[LoanTerms]:
    return [LoanTerms(*row) for row in conn.execute(select(*COLUMNS).order_by(loans.c.id))]


def add_loan(
    conn: Connection,
    *,
    payee_key: str,
    lender: str,
    kind: str,
    purpose: str | None,
    rate_bps: int,
    outstanding_paise: int,
    remaining_months: int,
    emi_paise: int,
    as_of: date,
) -> LoanTerms:
    row = conn.execute(
        insert(loans)
        .values(
            payee_key=payee_key,
            lender=lender,
            kind=kind,
            purpose=purpose,
            rate_bps=rate_bps,
            outstanding_paise=outstanding_paise,
            remaining_months=remaining_months,
            emi_paise=emi_paise,
            as_of=as_of,
        )
        .returning(*COLUMNS)
    ).one()
    return LoanTerms(*row)


def update_loan(conn: Connection, loan_id: int, **fields) -> LoanTerms | None:
    row = conn.execute(
        update(loans)
        .where(loans.c.id == loan_id)
        .values(**fields, updated_at=func.now())
        .returning(*COLUMNS)
    ).first()
    return None if row is None else LoanTerms(*row)


def delete_loan(conn: Connection, loan_id: int) -> bool:
    removed = conn.execute(delete(loans).where(loans.c.id == loan_id).returning(loans.c.id))
    return removed.first() is not None


def dismiss(conn: Connection, key: str) -> None:
    conn.execute(pg_insert(dismissed_alerts).values(key=key).on_conflict_do_nothing())


def dismissed_keys(conn: Connection) -> set[str]:
    return set(conn.execute(select(dismissed_alerts.c.key)).scalars())
