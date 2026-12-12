from datetime import date

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import IntegrityError

from paisa_pilot.demo.seed import wipe
from paisa_pilot.insights.ious import Repayment
from paisa_pilot.storage.ious import (
    add_iou,
    add_repayment,
    delete_iou,
    delete_repayment,
    list_ious,
    list_repayments,
)
from paisa_pilot.storage.schema import statements, transactions

pytestmark = pytest.mark.integration


def add_rows(conn, account="test-ious"):
    """One statement with a ₹6,000 transfer out and a ₹2,000 transfer back; their ids."""
    statement_id = conn.execute(
        insert(statements)
        .values(account=account, file_sha256="f" * 64, status="verified")
        .returning(statements.c.id)
    ).scalar_one()
    ids = []
    for day, direction, paise, way in [
        (14, "debit", 6_000_00, "DR"),
        (20, "credit", 2_000_00, "CR"),
    ]:
        ids.append(
            conn.execute(
                insert(transactions)
                .values(
                    statement_id=statement_id,
                    account=account,
                    txn_date=date(2026, 8, day),
                    narration=f"UPI/{way}/1/ANKIT VERMA",
                    direction=direction,
                    amount_paise=paise,
                    occurrence=1,
                    category="person_transfer",
                    category_source="llm",
                )
                .returning(transactions.c.id)
            ).scalar_one()
        )
    return ids


def test_iou_round_trip(conn):
    wipe(conn)
    debit, credit = add_rows(conn)
    iou = add_iou(conn, txn_id=debit, kind="lent", owed_paise=6_000_00, person="Ankit", note=None)
    assert (iou.txn_id, iou.kind, iou.owed_paise, iou.person) == (debit, "lent", 6_000_00, "Ankit")
    assert list_ious(conn) == [iou]
    repayment = add_repayment(conn, iou.id, credit, 2_000_00)
    assert repayment == Repayment(iou.id, credit, 2_000_00)
    assert list_repayments(conn) == [repayment]
    assert delete_repayment(conn, iou.id, credit)
    assert not delete_repayment(conn, iou.id, credit)
    assert list_repayments(conn) == []
    assert delete_iou(conn, iou.id)
    assert not delete_iou(conn, iou.id)
    assert list_ious(conn) == []


def test_one_iou_per_transaction(conn):
    wipe(conn)
    debit, _ = add_rows(conn)
    add_iou(conn, txn_id=debit, kind="lent", owed_paise=1, person="Ankit", note=None)
    with pytest.raises(IntegrityError):
        add_iou(conn, txn_id=debit, kind="lent", owed_paise=1, person="Ankit", note=None)


def test_deleting_iou_removes_repayments(conn):
    wipe(conn)
    debit, credit = add_rows(conn)
    iou = add_iou(conn, txn_id=debit, kind="lent", owed_paise=6_000_00, person="A", note="x")
    add_repayment(conn, iou.id, credit, 2_000_00)
    delete_iou(conn, iou.id)
    assert list_repayments(conn) == []


@pytest.mark.parametrize(
    "fields",
    [dict(kind="gift", owed_paise=1), dict(kind="lent", owed_paise=0)],
)
def test_iou_constraints(conn, fields):
    wipe(conn)
    debit, _ = add_rows(conn)
    with pytest.raises(IntegrityError):
        add_iou(conn, txn_id=debit, person="Ankit", note=None, **fields)


def test_repayment_amount_must_be_positive(conn):
    wipe(conn)
    debit, credit = add_rows(conn)
    iou = add_iou(conn, txn_id=debit, kind="lent", owed_paise=1, person="Ankit", note=None)
    with pytest.raises(IntegrityError):
        add_repayment(conn, iou.id, credit, 0)
