"""Cards, card bills and the Gmail connection. Money goes out as rupee text."""

import argparse
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict

from paisa_pilot.api.deps import ConnDep, MailboxDep
from paisa_pilot.api.insights import as_json
from paisa_pilot.cardbills.reader import ISSUERS
from paisa_pilot.cardbills.sync import sync_now
from paisa_pilot.importer import account_label
from paisa_pilot.insights.reports import bills_now
from paisa_pilot.storage.cards import add_card, delete_card, delete_unread, list_cards
from paisa_pilot.storage.tokens import token_status

router = APIRouter()

UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT
LAST4 = re.compile(r"[0-9]{4}")
ADDRESS = re.compile(r"[^@\s<>()\[\],;:\"]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
PAYEE_WORD = re.compile(r"[A-Z0-9 ]{2,30}")
MAX_SENDERS = 5
GOOGLE_TESTING_DAYS = 7  # Google ends a Testing-mode grant after this many days


class CardIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str
    issuer: str
    last4: str
    senders: list[str]
    payee_match: str | None = None


def _refuse(message: str) -> HTTPException:
    return HTTPException(UNPROCESSABLE, message)


@router.get("/cards/issuers")
def get_issuers() -> list[dict[str, Any]]:
    return [{"key": i.key, "name": i.name, "payee_match": i.payee_match} for i in ISSUERS.values()]


@router.get("/cards")
def get_cards(conn: ConnDep) -> list[dict[str, Any]]:
    return as_json(list_cards(conn))


@router.post("/cards", status_code=status.HTTP_201_CREATED)
def post_card(body: CardIn, conn: ConnDep) -> dict[str, Any]:
    issuer = ISSUERS.get(body.issuer)
    if issuer is None:
        raise _refuse(f"issuer must be one of {', '.join(ISSUERS)}")
    if not LAST4.fullmatch(body.last4):
        raise _refuse("last4 must be the card's last four digits")
    try:
        label = account_label(body.label)
    except argparse.ArgumentTypeError as error:
        raise _refuse(str(error)) from error
    if len(label) > 40:
        raise _refuse("a card label is at most 40 characters")
    senders = list(dict.fromkeys(s.strip().lower() for s in body.senders))
    if not 1 <= len(senders) <= MAX_SENDERS or not all(ADDRESS.fullmatch(s) for s in senders):
        raise _refuse(f"give 1 to {MAX_SENDERS} email addresses the bills come from")
    word = issuer.payee_match
    if body.payee_match is not None:
        word = " ".join(body.payee_match.split()).upper()
    if word is None or not PAYEE_WORD.fullmatch(word):
        raise _refuse("payee_match: the word a payment to this card shows in your statement")

    for card in list_cards(conn):
        if card.label == label or (card.issuer, card.last4) == (issuer.key, body.last4):
            raise HTTPException(status.HTTP_409_CONFLICT, "this card is already set up")
    card = add_card(
        conn, label=label, issuer=issuer.key, last4=body.last4, senders=senders, payee_match=word
    )
    return as_json(card)


@router.delete("/cards/{label}", status_code=status.HTTP_204_NO_CONTENT)
def remove_card(label: str, conn: ConnDep) -> Response:
    if not delete_card(conn, label):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such card")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _gmail(conn, mode: str) -> dict[str, Any]:
    if mode == "demo":
        return {
            "status": "demo",
            "connected_at": None,
            "last_synced_at": None,
            "reconnect_by": None,
        }
    token = token_status(conn)
    if token is None:
        state = "not_connected"
    elif token.needs_reconnect:
        state = "needs_reconnect"
    else:
        state = "connected"
    return {
        "status": state,
        "connected_at": token and token.connected_at.isoformat(),
        "last_synced_at": token and token.last_synced_at and token.last_synced_at.isoformat(),
        "reconnect_by": token
        and (token.connected_at + timedelta(days=GOOGLE_TESTING_DAYS)).date().isoformat(),
    }


@router.get("/bills")
def get_bills(request: Request, conn: ConnDep) -> dict[str, Any]:
    return {"gmail": _gmail(conn, request.app.state.mode), **as_json(bills_now(conn, date.today()))}


@router.post("/bills/sync")
def sync(conn: ConnDep, open_mailbox: MailboxDep) -> dict[str, Any]:
    return as_json(sync_now(conn, open_mailbox, datetime.now(UTC)))


@router.delete("/bills/unread/{unread_id}", status_code=status.HTTP_204_NO_CONTENT)
def dismiss_unread(unread_id: int, conn: ConnDep) -> Response:
    if not delete_unread(conn, unread_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such email")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
