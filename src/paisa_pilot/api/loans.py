"""Loans: confirm a found EMI as a loan, keep its figures, compare prepaying with investing.

The comparison shows both outcomes and both assumptions. It never recommends either.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.api.insights import as_json
from paisa_pilot.api.preferences import paise_from_rupees
from paisa_pilot.insights.loans import loan_status, payoff, prepay_comparison
from paisa_pilot.insights.reports import loans_now
from paisa_pilot.storage import loans as store
from paisa_pilot.storage.schema import LOAN_KINDS

router = APIRouter()

PERCENT = re.compile(r"^\d{1,2}(\.\d{1,2})?$")
MAX_RATE_BPS = 5000


class LoanIn(BaseModel):
    payee_key: str = Field(min_length=1)
    lender: str = Field(min_length=1, max_length=64)
    kind: Literal[LOAN_KINDS]  # type: ignore[valid-type]
    purpose: str | None = Field(None, max_length=64)
    rate_pct: str
    outstanding_rupees: str
    remaining_months: int = Field(ge=1, le=600)
    as_of: date
    emi_rupees: str | None = None  # defaults to the EMI found in the statements


def bps_from_percent(text: str) -> int:
    """'10.5' to 1050, exactly. At most 50%."""
    text = text.strip()
    if not PERCENT.match(text) or Decimal(text) * 100 > MAX_RATE_BPS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "use a yearly rate like 10.5, up to 50"
        )
    return int(Decimal(text) * 100)


def unprocessable(error: ValueError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))


def _fields(body: LoanIn, emi_paise: int) -> dict[str, Any]:
    fields = {
        "payee_key": body.payee_key,
        "lender": body.lender.strip(),
        "kind": body.kind,
        "purpose": body.purpose,
        "rate_bps": bps_from_percent(body.rate_pct),
        "outstanding_paise": paise_from_rupees(body.outstanding_rupees),
        "remaining_months": body.remaining_months,
        "emi_paise": emi_paise,
        "as_of": body.as_of,
    }
    if fields["outstanding_paise"] <= 0 or emi_paise <= 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "outstanding and EMI must be more than zero"
        )
    try:
        payoff(fields["outstanding_paise"], fields["rate_bps"], emi_paise)
    except ValueError as error:
        raise unprocessable(error) from error
    return fields


@router.get("/loans")
def get_loans(conn: ConnDep) -> dict[str, Any]:
    return as_json(loans_now(conn, date.today()))


@router.post("/loans", status_code=status.HTTP_201_CREATED)
def create_loan(body: LoanIn, conn: ConnDep) -> dict[str, Any]:
    if body.payee_key in {loan.payee_key for loan in store.list_loans(conn)}:
        raise HTTPException(status.HTTP_409_CONFLICT, "this payee already has a loan")
    if body.emi_rupees is not None:
        emi = paise_from_rupees(body.emi_rupees)
    else:
        proposals = {p.payee_key: p for p in loans_now(conn, date.today()).proposals}
        if body.payee_key not in proposals:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, "no EMI found for this payee; give emi_rupees"
            )
        emi = proposals[body.payee_key].median_paise
    fields = _fields(body, emi)
    return as_json(loan_status(store.add_loan(conn, **fields)))


@router.put("/loans/{loan_id}")
def put_loan(loan_id: int, body: LoanIn, conn: ConnDep) -> dict[str, Any]:
    current = next((loan for loan in store.list_loans(conn) if loan.id == loan_id), None)
    if current is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such loan")
    emi = current.emi_paise if body.emi_rupees is None else paise_from_rupees(body.emi_rupees)
    fields = _fields(body, emi)
    try:
        with conn.begin_nested():
            updated = store.update_loan(conn, loan_id, **fields)
    except IntegrityError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "this payee already has a loan") from error
    return as_json(loan_status(updated))


@router.delete("/loans/{loan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_loan(loan_id: int, conn: ConnDep) -> Response:
    if not store.delete_loan(conn, loan_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such loan")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/loans/{loan_id}/prepay")
def get_prepay(
    loan_id: int, amount_rupees: str, return_rate_pct: str, conn: ConnDep
) -> dict[str, Any]:
    loan = next((loan for loan in store.list_loans(conn) if loan.id == loan_id), None)
    if loan is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such loan")
    amount = paise_from_rupees(amount_rupees)
    try:
        comparison = prepay_comparison(loan, amount, bps_from_percent(return_rate_pct))
    except ValueError as error:
        raise unprocessable(error) from error
    return as_json(comparison)
