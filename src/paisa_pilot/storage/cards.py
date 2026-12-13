"""The owner's cards, the bills read for them, the emails that couldn't be read, and the
fingerprints of every email already looked at. Storage only: the API checks the input."""

import hashlib
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection, delete, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.cardbills.reader import BillFigures
from paisa_pilot.cardbills.status import Card, StoredBill
from paisa_pilot.storage.schema import (
    card_bills,
    cards,
    oauth_tokens,
    seen_emails,
    unread_emails,
)

CARD_COLUMNS = [
    cards.c.id,
    cards.c.label,
    cards.c.issuer,
    cards.c.last4,
    cards.c.senders,
    cards.c.payee_match,
]
BILL_COLUMNS = [
    card_bills.c.id,
    card_bills.c.card_id,
    card_bills.c.statement_date,
    card_bills.c.due_date,
    card_bills.c.total_due_paise,
    card_bills.c.minimum_due_paise,
    card_bills.c.received_on,
]
UNREAD_COLUMNS = [
    unread_emails.c.id,
    unread_emails.c.sender,
    unread_emails.c.received_on,
    unread_emails.c.reason,
]


@dataclass(frozen=True)
class UnreadEmail:
    id: int
    sender: str
    received_on: date
    reason: str  # one of cardbills.errors.REASONS


def _card(row) -> Card:
    return Card(row.id, row.label, row.issuer, row.last4, tuple(row.senders), row.payee_match)


def list_cards(conn: Connection) -> list[Card]:
    return [_card(row) for row in conn.execute(select(*CARD_COLUMNS).order_by(cards.c.id))]


def add_card(
    conn: Connection,
    *,
    label: str,
    issuer: str,
    last4: str,
    senders: list[str],
    payee_match: str,
) -> Card:
    row = conn.execute(
        insert(cards)
        .values(label=label, issuer=issuer, last4=last4, senders=senders, payee_match=payee_match)
        .returning(*CARD_COLUMNS)
    ).one()
    # The new card's statement may have come before the last sync: the next sync looks back
    # the full first-time window again. Emails already read are skipped by their fingerprint.
    conn.execute(update(oauth_tokens).values(last_synced_at=None))
    return _card(row)


def delete_card(conn: Connection, label: str) -> bool:
    """Its bills go with it."""
    removed = conn.execute(delete(cards).where(cards.c.label == label).returning(cards.c.id))
    return removed.first() is not None


def list_bills(conn: Connection) -> list[StoredBill]:
    rows = conn.execute(select(*BILL_COLUMNS).order_by(card_bills.c.due_date, card_bills.c.id))
    return [StoredBill(*row) for row in rows]


def add_bill(
    conn: Connection, *, card_id: int, figures: BillFigures, received_on: date, source_hash: str
) -> int:
    """With no statement date in the email, the email's own date stands in for it."""
    return conn.execute(
        insert(card_bills)
        .values(
            card_id=card_id,
            statement_date=figures.statement_date or received_on,
            due_date=figures.due_date,
            total_due_paise=figures.total_paise,
            minimum_due_paise=figures.minimum_paise,
            received_on=received_on,
            source_hash=source_hash,
        )
        .returning(card_bills.c.id)
    ).scalar_one()


def find_bill(conn: Connection, card_id: int, due_date: date) -> StoredBill | None:
    row = conn.execute(
        select(*BILL_COLUMNS).where(
            card_bills.c.card_id == card_id, card_bills.c.due_date == due_date
        )
    ).first()
    return None if row is None else StoredBill(*row)


def add_unread(conn: Connection, *, sender: str, received_on: date, reason: str) -> None:
    conn.execute(
        insert(unread_emails).values(sender=sender, received_on=received_on, reason=reason)
    )


def list_unread(conn: Connection) -> list[UnreadEmail]:
    rows = conn.execute(
        select(*UNREAD_COLUMNS).order_by(
            unread_emails.c.received_on.desc(), unread_emails.c.id.desc()
        )
    )
    return [UnreadEmail(*row) for row in rows]


def delete_unread(conn: Connection, unread_id: int) -> bool:
    removed = conn.execute(
        delete(unread_emails).where(unread_emails.c.id == unread_id).returning(unread_emails.c.id)
    )
    return removed.first() is not None


def email_hash(message_id: str) -> str:
    """A fingerprint of the mail provider's message id: enough to spot the same email again,
    useless for finding the email."""
    return hashlib.sha256(message_id.encode()).hexdigest()


def mark_seen(conn: Connection, source_hash: str) -> bool:
    """True the first time an email is seen, False every time after."""
    added = conn.execute(
        pg_insert(seen_emails)
        .values(source_hash=source_hash)
        .on_conflict_do_nothing()
        .returning(seen_emails.c.source_hash)
    )
    return added.first() is not None


def was_seen(conn: Connection, source_hash: str) -> bool:
    found = conn.execute(
        select(seen_emails.c.source_hash).where(seen_emails.c.source_hash == source_hash)
    )
    return found.first() is not None
