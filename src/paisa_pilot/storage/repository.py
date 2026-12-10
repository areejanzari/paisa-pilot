"""Saving parsed statements. The only code that writes statements and transactions."""

import hashlib
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Connection, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.parsers.bank.models import Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.schema import statements, transactions


class StatementRejected(Exception):
    """A statement that did not add up is never stored."""


@dataclass(frozen=True)
class SaveResult:
    statement_id: int
    already_imported: bool  # this exact file was saved before; nothing new was written
    inserted: int  # transactions stored now
    skipped: int  # transactions already stored from an overlapping statement


def file_sha256(path: Path) -> str:
    """A fingerprint of the file's bytes: the same file always gives the same value."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def with_occurrence(rows: list[Transaction]) -> list[tuple[Transaction, int]]:
    """Number identical transactions on the same day 1, 2, 3... in statement order.

    Two identical ₹20 teas on one day stay two transactions, and the same two rows seen
    again in an overlapping statement get the same numbers, so they match up.
    """
    seen: Counter[tuple] = Counter()
    numbered = []
    for t in rows:
        key = (t.txn_date, t.direction, t.amount_paise, t.narration)
        seen[key] += 1
        numbered.append((t, seen[key]))
    return numbered


def save_statement(
    conn: Connection, account: str, sha256: str, result: StatementResult
) -> SaveResult:
    """Store a verified or partial statement and its transactions.

    Runs on the caller's connection, so the caller decides the transaction: either
    everything is saved, or nothing is.
    """
    if result.status is Status.FAILED:
        raise StatementRejected(result.reason or "the statement did not add up")

    existing = conn.execute(
        select(statements.c.id).where(statements.c.file_sha256 == sha256)
    ).scalar()
    if existing is not None:
        return SaveResult(existing, already_imported=True, inserted=0, skipped=0)

    period_start, period_end = result.period or (None, None)
    statement_id = conn.execute(
        insert(statements)
        .values(
            account=account,
            file_sha256=sha256,
            period_start=period_start,
            period_end=period_end,
            status=result.status.value,
            opening_balance_paise=result.summary.opening_balance_paise,
            closing_balance_paise=result.summary.closing_balance_paise,
        )
        .returning(statements.c.id)
    ).scalar_one()

    rows = [
        {
            "statement_id": statement_id,
            "account": account,
            "txn_date": t.txn_date,
            "value_date": t.value_date,
            "narration": t.narration,
            "direction": t.direction.value,
            "amount_paise": t.amount_paise,
            "balance_paise": t.balance_paise,
            "occurrence": occurrence,
        }
        for t, occurrence in with_occurrence(result.transactions)
    ]
    inserted = 0
    if rows:
        # A transaction already stored from an overlapping statement is skipped, not an error.
        new_ids = conn.execute(
            pg_insert(transactions)
            .values(rows)
            .on_conflict_do_nothing(constraint="uq_transactions_identity")
            .returning(transactions.c.id)
        ).all()
        inserted = len(new_ids)
    return SaveResult(
        statement_id, already_imported=False, inserted=inserted, skipped=len(rows) - inserted
    )
