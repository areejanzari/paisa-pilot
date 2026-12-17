from datetime import date

import pytest
from sqlalchemy import insert, select

from paisa_pilot.categoriser import Category, payee_key
from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.payees import save_name
from paisa_pilot.storage.schema import statements, transactions
from paisa_pilot.storage.transactions import (
    CategoryRefused,
    TxnFilter,
    list_transactions,
    set_category,
)


def add(conn, rows: list[tuple]) -> list[int]:
    """rows: (account, date, direction, paise, narration, category). Returns the new ids."""
    wipe(conn)
    statement_id = conn.execute(
        insert(statements)
        .values(account="a", file_sha256="f" * 64, status="verified")
        .returning(statements.c.id)
    ).scalar_one()
    ids = []
    for n, (account, day, direction, paise, narration, category) in enumerate(rows):
        ids.append(
            conn.execute(
                insert(transactions)
                .values(
                    statement_id=statement_id,
                    account=account,
                    txn_date=day,
                    direction=direction,
                    amount_paise=paise,
                    narration=narration,
                    occurrence=n + 1,
                    category=category,
                    category_source=None if category is None else "llm",
                )
                .returning(transactions.c.id)
            ).scalar_one()
        )
    return ids


def sample(conn) -> list[int]:
    return add(
        conn,
        [
            ("hdfc", date(2026, 11, 3), "debit", 25_000, "UPI/111/CAFE ONE/x", "food"),
            ("hdfc", date(2026, 11, 3), "debit", 90_000, "UPI/222/BIG MART/x", "groceries"),
            ("jio", date(2026, 11, 20), "credit", 5_000_000, "NEFT SALARY ACME", "salary"),
            ("hdfc", date(2026, 10, 30), "debit", 12_000, "UPI/333/CAFE ONE/x", "food"),
            ("jio", date(2026, 11, 25), "debit", 40_000, "UPI/444/TAXI/x", None),
        ],
    )


@pytest.mark.integration
def test_list_filters_and_pages(conn):
    ids = sample(conn)
    save_name(conn, payee_key("UPI/111/CAFE ONE/x", "debit"), "Cafe One", "user")

    everything = list_transactions(conn, TxnFilter())
    assert everything.total == 5
    assert [r.txn_date for r in everything.rows] == sorted(
        (r.txn_date for r in everything.rows), reverse=True
    )
    same_day = [r.id for r in everything.rows if r.txn_date == date(2026, 11, 3)]
    assert same_day == sorted(same_day, reverse=True)  # id desc inside a day

    def ids_for(f: TxnFilter) -> set[int]:
        return {r.id for r in list_transactions(conn, f).rows}

    assert len(ids_for(TxnFilter(month=date(2026, 11, 15)))) == 4
    assert ids_for(TxnFilter(day=date(2026, 11, 3))) == {ids[0], ids[1]}
    assert ids_for(TxnFilter(account="jio")) == {ids[2], ids[4]}
    assert ids_for(TxnFilter(category="food")) == {ids[0], ids[3]}
    assert ids_for(TxnFilter(under_paise=30_000)) == {ids[0], ids[3]}
    assert ids_for(TxnFilter(direction="credit")) == {ids[2]}
    assert ids_for(TxnFilter(text="big mart")) == {ids[1]}  # narration, any case
    # The stored name matches both rows of that payee, even when the narration lacks it.
    assert ids_for(TxnFilter(text="cafe one")) == {ids[0], ids[3]}
    save_name(conn, payee_key("UPI/444/TAXI/x", "debit"), "Ola Rides", "user")
    assert ids_for(TxnFilter(text="OLA")) == {ids[4]}
    named = {r.id: r.payee_name for r in list_transactions(conn, TxnFilter()).rows}
    assert named[ids[0]] == "Cafe One" and named[ids[1]] is None

    first = list_transactions(conn, TxnFilter(), page=1, page_size=2)
    last = list_transactions(conn, TxnFilter(), page=3, page_size=2)
    assert (len(first.rows), first.total, first.page, first.page_size) == (2, 5, 1, 2)
    assert len(last.rows) == 1
    texted = list_transactions(conn, TxnFilter(text="cafe"), page=2, page_size=1)
    assert (len(texted.rows), texted.total) == (1, 2)


@pytest.mark.integration
def test_set_category_user_label(conn):
    ids = sample(conn)
    assert set_category(conn, ids[4], Category.TRAVEL, same_payee=False) == 1
    row = conn.execute(
        select(transactions.c.category, transactions.c.category_source).where(
            transactions.c.id == ids[4]
        )
    ).one()
    assert tuple(row) == ("travel", "user")
    assert set_category(conn, ids[0], Category.FOOD, same_payee=False) == 1


@pytest.mark.integration
def test_set_category_same_payee(conn):
    ids = add(
        conn,
        [
            ("a", date(2026, 11, 1), "debit", 100, "UPI/111/CAFE ONE/x", "shopping"),
            ("a", date(2026, 11, 2), "debit", 100, "UPI/222/CAFE ONE/x", "shopping"),
            ("b", date(2026, 11, 3), "debit", 100, "upi/333/cafe one/x", None),
            ("a", date(2026, 11, 4), "debit", 100, "UPI/444/BIG MART/x", "shopping"),
        ],
    )
    assert set_category(conn, ids[0], Category.FOOD, same_payee=True) == 3

    def state(txn_id: int) -> tuple:
        t = transactions.c
        return tuple(
            conn.execute(select(t.category, t.category_source).where(t.id == txn_id)).one()
        )

    assert [state(i) for i in ids[:3]] == [("food", "user")] * 3
    assert state(ids[3]) == ("shopping", "llm")


@pytest.mark.integration
def test_debit_cannot_be_salary(conn):
    ids = sample(conn)
    for category in (Category.SALARY, Category.INTEREST, Category.REFUND):
        with pytest.raises(CategoryRefused):
            set_category(conn, ids[0], category, same_payee=False)
    t = transactions.c
    row = conn.execute(select(t.category, t.category_source).where(t.id == ids[0])).one()
    assert tuple(row) == ("food", "llm")
    # A credit may take them.
    assert set_category(conn, ids[2], Category.REFUND, same_payee=False) == 1


@pytest.mark.integration
def test_unknown_id_returns_none(conn):
    sample(conn)
    assert set_category(conn, 999_999_999, Category.FOOD, same_payee=False) is None


@pytest.mark.integration
def test_under_is_debits_only(conn):
    ids = add(
        conn,
        [
            ("a", date(2026, 11, 1), "debit", 12_000, "UPI/111/CAFE ONE/x", "food"),
            ("a", date(2026, 11, 2), "credit", 9_900, "UPI/REFUND/CAFE ONE", "refund"),
            ("a", date(2026, 11, 3), "credit", 4_100, "INT.PD:SAVINGS", "interest"),
        ],
    )
    found = list_transactions(conn, TxnFilter(under_paise=50_000))
    assert [r.id for r in found.rows] == [ids[0]]
    assert found.total == 1
