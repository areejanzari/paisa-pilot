"""Who owes me: mark a transfer to a person as lent or split, and confirm repayments.

Every rule on amounts is checked here, before anything is saved.
"""

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import Connection, select

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.api.insights import as_json
from paisa_pilot.api.preferences import paise_from_rupees
from paisa_pilot.insights.data import Txn
from paisa_pilot.insights.ious import IouStatus, counterparty, unused_paise
from paisa_pilot.insights.reports import iou_candidates, ious_now, load_ious
from paisa_pilot.mcp.finance_server import rupees
from paisa_pilot.storage import ious as store
from paisa_pilot.storage.loans import dismiss
from paisa_pilot.storage.schema import IOU_KINDS, transactions

router = APIRouter(prefix="/ious")

PERSON_MAX = 40


class IouIn(BaseModel):
    txn_id: int
    kind: Literal[IOU_KINDS]  # type: ignore[valid-type]
    person: str
    note: str | None = Field(None, max_length=200)
    owed_rupees: str | None = None  # split only; lent is the whole transfer


class RepaymentIn(BaseModel):
    txn_id: int
    amount_rupees: str | None = None  # defaults to the most that can count


def unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def load_txn(conn: Connection, txn_id: int) -> Txn:
    t = transactions.c
    row = conn.execute(
        select(
            t.id, t.account, t.txn_date, t.direction, t.amount_paise, t.narration, t.category
        ).where(t.id == txn_id)
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such transaction")
    return Txn(*row)


def status_of(conn: Connection, iou_id: int) -> IouStatus:
    found = next((s for s in ious_now(conn, date.today()).ious if s.iou.id == iou_id), None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such IOU")
    return found


@router.get("")
def get_ious(conn: ConnDep) -> dict[str, Any]:
    return as_json(ious_now(conn, date.today()))


@router.get("/candidates")
def get_candidates(conn: ConnDep) -> list[dict[str, Any]]:
    return [
        {
            "txn_id": t.id,
            "txn_date": t.txn_date.isoformat(),
            "account": t.account,
            "counterparty": counterparty(t),
            "amount_rupees": rupees(t.amount_paise),
        }
        for t in iou_candidates(conn, date.today())
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def mark(body: IouIn, conn: ConnDep) -> dict[str, Any]:
    debit = load_txn(conn, body.txn_id)
    if debit.direction != "debit" or debit.category != "person_transfer":
        raise unprocessable("only a transfer to a person can be marked")
    if body.txn_id in {iou.txn_id for iou in store.list_ious(conn)}:
        raise HTTPException(status.HTTP_409_CONFLICT, "this transfer is already marked")
    person = " ".join(body.person.split())
    if not 1 <= len(person) <= PERSON_MAX:
        raise unprocessable(f"give the person's name, up to {PERSON_MAX} characters")
    if body.kind == "lent":
        if body.owed_rupees is not None:
            raise unprocessable("a loan is the whole transfer; leave out owed_rupees")
        owed = debit.amount_paise
    else:
        if body.owed_rupees is None:
            raise unprocessable("say how much of the split is owed to you")
        owed = paise_from_rupees(body.owed_rupees)
        if not 0 < owed <= debit.amount_paise:
            raise unprocessable("the amount owed must be above 0 and at most the transfer")
    iou = store.add_iou(
        conn, txn_id=debit.id, kind=body.kind, owed_paise=owed, person=person, note=body.note
    )
    return as_json(status_of(conn, iou.id))


@router.delete("/{iou_id}", status_code=status.HTTP_204_NO_CONTENT)
def unmark(iou_id: int, conn: ConnDep) -> Response:
    if not store.delete_iou(conn, iou_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such IOU")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{iou_id}/repayments", status_code=status.HTTP_201_CREATED)
def confirm(iou_id: int, body: RepaymentIn, conn: ConnDep) -> dict[str, Any]:
    current = status_of(conn, iou_id)
    credit = load_txn(conn, body.txn_id)
    if body.txn_id in {line.txn_id for line in current.repayments}:
        raise HTTPException(status.HTTP_409_CONFLICT, "already confirmed for this IOU")
    # Suggestions match the person's name; confirming doesn't, because banks word the same
    # person differently. The owner decides; the amount caps stop double counting.
    if credit.direction != "credit" or credit.txn_date < current.lent_on:
        raise unprocessable("only money received on or after the transfer can be a repayment")
    _, repayments = load_ious(conn)
    most = min(unused_paise(credit, repayments), current.outstanding_paise)
    amount = most if body.amount_rupees is None else paise_from_rupees(body.amount_rupees)
    if not 0 < amount <= most:
        raise unprocessable(
            "a repayment must be above 0, at most what is still owed and what is left of the credit"
        )
    store.add_repayment(conn, iou_id, credit.id, amount)
    return as_json(status_of(conn, iou_id))


@router.delete("/{iou_id}/repayments/{txn_id}", status_code=status.HTTP_204_NO_CONTENT)
def unconfirm(iou_id: int, txn_id: int, conn: ConnDep) -> Response:
    if not store.delete_repayment(conn, iou_id, txn_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such repayment")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{iou_id}/suggestions/{txn_id}/dismiss", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_suggestion(iou_id: int, txn_id: int, conn: ConnDep) -> Response:
    current = status_of(conn, iou_id)
    found = next((s for s in current.suggestions if s.txn_id == txn_id), None)
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such suggestion")
    dismiss(conn, found.key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
