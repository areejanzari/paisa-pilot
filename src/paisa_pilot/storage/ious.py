"""Transfers the owner marked as lent or split, and the repayments they confirmed.

Storage only: the rules on amounts are checked by the API before anything is saved.
"""

from sqlalchemy import Connection, delete, insert, select

from paisa_pilot.insights.ious import Iou, Repayment
from paisa_pilot.storage.schema import iou_repayments, ious

IOU_COLUMNS = [
    ious.c.id,
    ious.c.txn_id,
    ious.c.kind,
    ious.c.owed_paise,
    ious.c.person,
    ious.c.note,
]
REPAYMENT_COLUMNS = [
    iou_repayments.c.iou_id,
    iou_repayments.c.txn_id,
    iou_repayments.c.amount_paise,
]


def list_ious(conn: Connection) -> list[Iou]:
    return [Iou(*row) for row in conn.execute(select(*IOU_COLUMNS).order_by(ious.c.id))]


def add_iou(
    conn: Connection, *, txn_id: int, kind: str, owed_paise: int, person: str, note: str | None
) -> Iou:
    row = conn.execute(
        insert(ious)
        .values(txn_id=txn_id, kind=kind, owed_paise=owed_paise, person=person, note=note)
        .returning(*IOU_COLUMNS)
    ).one()
    return Iou(*row)


def delete_iou(conn: Connection, iou_id: int) -> bool:
    """Its repayments go with it."""
    return (
        conn.execute(delete(ious).where(ious.c.id == iou_id).returning(ious.c.id)).first()
        is not None
    )


def list_repayments(conn: Connection) -> list[Repayment]:
    rows = conn.execute(select(*REPAYMENT_COLUMNS).order_by(iou_repayments.c.id))
    return [Repayment(*row) for row in rows]


def add_repayment(conn: Connection, iou_id: int, txn_id: int, amount_paise: int) -> Repayment:
    row = conn.execute(
        insert(iou_repayments)
        .values(iou_id=iou_id, txn_id=txn_id, amount_paise=amount_paise)
        .returning(*REPAYMENT_COLUMNS)
    ).one()
    return Repayment(*row)


def delete_repayment(conn: Connection, iou_id: int, txn_id: int) -> bool:
    removed = conn.execute(
        delete(iou_repayments)
        .where(iou_repayments.c.iou_id == iou_id, iou_repayments.c.txn_id == txn_id)
        .returning(iou_repayments.c.id)
    ).first()
    return removed is not None
