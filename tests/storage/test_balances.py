from datetime import date
from itertools import count

import pytest
from sqlalchemy import insert

from paisa_pilot.demo.seed import wipe
from paisa_pilot.insights.emergency import AccountBalance
from paisa_pilot.storage.queries import latest_balances
from paisa_pilot.storage.schema import statements, transactions

pytestmark = pytest.mark.integration

_files = count(1)


def statement(conn, account, end, closing):
    return conn.execute(
        insert(statements)
        .values(
            account=account,
            file_sha256=f"{next(_files):064d}",
            status="verified" if closing is not None else "partial",
            period_start=date(2026, 11, 1),
            period_end=end,
            closing_balance_paise=closing,
        )
        .returning(statements.c.id)
    ).scalar_one()


def row(conn, statement_id, account, day, balance, n=1):
    conn.execute(
        insert(transactions).values(
            statement_id=statement_id,
            account=account,
            txn_date=day,
            narration=f"UPI/DR/{n}/SHOP",
            direction="debit",
            amount_paise=100,
            balance_paise=balance,
            occurrence=1,
        )
    )


def test_statement_closing_when_it_is_later(conn):
    wipe(conn)
    s = statement(conn, "a", date(2026, 11, 30), 5_000_00)
    row(conn, s, "a", date(2026, 11, 28), 4_000_00)
    balances, none = latest_balances(conn)
    assert balances == {"a": AccountBalance("a", date(2026, 11, 30), 5_000_00)}
    assert none == []


def test_last_transaction_when_it_is_later(conn):
    wipe(conn)
    s = statement(conn, "a", date(2026, 11, 30), 5_000_00)
    row(conn, s, "a", date(2026, 12, 2), 4_500_00)
    row(conn, s, "a", date(2026, 12, 2), 4_400_00, n=2)  # the same day: the later row wins
    assert latest_balances(conn)[0]["a"] == AccountBalance("a", date(2026, 12, 2), 4_400_00)


def test_statement_wins_on_the_same_date(conn):
    wipe(conn)
    s = statement(conn, "a", date(2026, 11, 30), 5_000_00)
    row(conn, s, "a", date(2026, 11, 30), 4_900_00)
    assert latest_balances(conn)[0]["a"].balance_paise == 5_000_00


def test_account_with_no_balance_is_listed(conn):
    wipe(conn)
    s = statement(conn, "b", date(2026, 11, 30), None)
    row(conn, s, "b", date(2026, 11, 28), None)
    s = statement(conn, "a", date(2026, 11, 30), 1_00)
    assert latest_balances(conn) == (
        {"a": AccountBalance("a", date(2026, 11, 30), 1_00)},
        ["b"],
    )


def test_partial_latest_statement_falls_back_to_rows(conn):
    wipe(conn)
    older = statement(conn, "a", date(2026, 10, 31), 9_000_00)
    newer = statement(conn, "a", date(2026, 11, 30), None)
    row(conn, older, "a", date(2026, 10, 30), 9_000_00)
    row(conn, newer, "a", date(2026, 11, 20), 7_000_00)
    assert latest_balances(conn)[0]["a"] == AccountBalance("a", date(2026, 11, 20), 7_000_00)
