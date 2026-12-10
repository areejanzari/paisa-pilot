from datetime import date

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.repository import (
    StatementRejected,
    save_statement,
    with_occurrence,
)
from paisa_pilot.storage.schema import statements, transactions


def txn(day: int, narration: str, paise: int, direction: Direction = Direction.DEBIT):
    return Transaction(
        txn_date=date(2026, 11, day), narration=narration, direction=direction, amount_paise=paise
    )


def statement(*rows: Transaction, status: Status = Status.VERIFIED) -> StatementResult:
    return StatementResult(
        status=status,
        transactions=list(rows),
        summary=StatementSummary(opening_balance_paise=1_000_000),
        period=(date(2026, 11, 1), date(2026, 11, 30)),
    )


def count(conn, table) -> int:
    return conn.execute(select(func.count()).select_from(table)).scalar_one()


# --- No database needed: these run in CI too ---


def test_identical_rows_on_a_day_are_numbered_in_order():
    tea = txn(3, "UPI/TEA STALL", 2_000)
    numbered = with_occurrence(
        [tea, txn(3, "UPI/SHOP", 50_000), tea, txn(4, "UPI/TEA STALL", 2_000)]
    )

    assert [occurrence for _, occurrence in numbered] == [1, 1, 2, 1]


# --- Against Postgres ---


@pytest.mark.integration
def test_saves_a_statement_and_its_transactions(conn):
    result = save_statement(
        conn, "test-account", "a" * 64, statement(txn(3, "A", 500), txn(5, "B", 700))
    )

    assert (result.already_imported, result.inserted, result.skipped) == (False, 2, 0)
    assert count(conn, transactions) >= 2
    status = conn.execute(
        select(statements.c.status).where(statements.c.id == result.statement_id)
    ).scalar_one()
    assert status == "verified"


@pytest.mark.integration
def test_the_same_file_twice_is_saved_once(conn):
    first = save_statement(conn, "test-account", "b" * 64, statement(txn(3, "A", 500)))
    before = count(conn, transactions)

    again = save_statement(conn, "test-account", "b" * 64, statement(txn(3, "A", 500)))

    assert again.already_imported
    assert again.statement_id == first.statement_id
    assert count(conn, transactions) == before


@pytest.mark.integration
def test_overlapping_statements_store_shared_transactions_once(conn):
    november = statement(txn(10, "A", 500), txn(20, "B", 700))
    late_november = statement(txn(20, "B", 700), txn(28, "C", 900))  # day 20 in both

    save_statement(conn, "test-account", "c" * 64, november)
    second = save_statement(conn, "test-account", "d" * 64, late_november)

    assert (second.inserted, second.skipped) == (1, 1)


@pytest.mark.integration
def test_two_identical_transactions_on_one_day_are_both_kept(conn):
    tea = txn(3, "UPI/TEA STALL", 2_000)

    result = save_statement(conn, "test-account", "e" * 64, statement(tea, tea))

    assert result.inserted == 2


@pytest.mark.integration
def test_a_partial_statement_is_stored_as_partial(conn):
    result = save_statement(
        conn, "test-account", "f" * 64, statement(txn(3, "A", 500), status=Status.PARTIAL)
    )

    status = conn.execute(
        select(statements.c.status).where(statements.c.id == result.statement_id)
    ).scalar_one()
    assert status == "partial"


@pytest.mark.integration
def test_a_failed_statement_is_never_stored(conn):
    before = count(conn, statements)

    with pytest.raises(StatementRejected):
        save_statement(conn, "test-account", "9" * 64, statement(status=Status.FAILED))

    assert count(conn, statements) == before


@pytest.mark.integration
def test_the_database_itself_refuses_a_zero_amount(conn):
    saved = save_statement(conn, "test-account", "8" * 64, statement(txn(3, "A", 500)))

    with pytest.raises(IntegrityError):
        conn.execute(
            insert(transactions).values(
                statement_id=saved.statement_id,
                account="test-account",
                txn_date=date(2026, 11, 3),
                narration="ZERO",
                direction="debit",
                amount_paise=0,
                occurrence=1,
            )
        )
