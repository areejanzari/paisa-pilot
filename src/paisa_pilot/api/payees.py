"""Correcting a payee's shop name. The user's name always wins over the model's."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.storage.payees import clean_name, save_name

router = APIRouter()


class PayeeName(BaseModel):
    payee_key: str
    name: str


@router.put("/payees/name")
def put_payee_name(body: PayeeName, conn: ConnDep) -> PayeeName:
    name = clean_name(body.name)
    if name is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "use a short name of up to 40 letters, without digits or @",
        )
    if not body.payee_key.strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "payee_key is empty")
    save_name(conn, body.payee_key, name, "user")
    return PayeeName(payee_key=body.payee_key, name=name)
