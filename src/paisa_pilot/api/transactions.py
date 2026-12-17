"""The payments list, and fixing a payment's category."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.api.insights import parse_month
from paisa_pilot.categoriser import Category
from paisa_pilot.jsonable import as_json
from paisa_pilot.storage.transactions import (
    CategoryRefused,
    TxnFilter,
    list_transactions,
    set_category,
)

router = APIRouter(prefix="/transactions")


def unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


class CategoryIn(BaseModel):
    category: str
    same_payee: bool = False


@router.get("")
def get_transactions(
    conn: ConnDep,
    month: str | None = None,
    day: date | None = None,
    account: str | None = None,
    category: str | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    under: Annotated[int | None, Query(ge=1, le=1_000_000_000)] = None,
    direction: str | None = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict[str, Any]:
    if category is not None and category not in {c.value for c in Category}:
        raise unprocessable(f"unknown category: {category}")
    if direction is not None and direction not in ("debit", "credit"):
        raise unprocessable("direction is debit or credit")
    f = TxnFilter(
        month=None if month is None else parse_month(month),
        day=day,
        account=account,
        category=category,
        text=q,
        under_paise=None if under is None else under * 100,
        direction=direction,
    )
    return as_json(list_transactions(conn, f, page, page_size))


@router.put("/{txn_id}/category")
def put_category(txn_id: int, body: CategoryIn, conn: ConnDep) -> dict[str, int]:
    try:
        category = Category(body.category)
    except ValueError:
        raise unprocessable(f"unknown category: {body.category}") from None
    try:
        changed = set_category(conn, txn_id, category, body.same_payee)
    except CategoryRefused as error:
        raise unprocessable(str(error)) from error
    if changed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such payment")
    return {"changed": changed}
