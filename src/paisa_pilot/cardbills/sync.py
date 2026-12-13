"""Read new bill emails and store what they say. The one entry point for the scheduler, the
API and the command line; never exposed to the chat agent."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Connection

from paisa_pilot.cardbills.email import parse_email, sender_of
from paisa_pilot.cardbills.errors import Unreadable
from paisa_pilot.cardbills.mailbox import Mailbox, NeedsReconnect, NotConnected
from paisa_pilot.cardbills.reader import read_figures
from paisa_pilot.cardbills.status import Card
from paisa_pilot.storage.cards import (
    add_bill,
    add_unread,
    email_hash,
    find_bill,
    list_cards,
    mark_seen,
    was_seen,
)
from paisa_pilot.storage.tokens import last_synced, mark_reconnect, mark_synced

FIRST_LOOK_BACK = timedelta(days=90)
OVERLAP = timedelta(days=1)  # so an email that arrived during the last sync isn't missed


@dataclass(frozen=True)
class SyncReport:
    status: str  # 'ok', 'needs_reconnect' or 'not_connected'
    new_bills: int
    unread: int
    already_seen: int


def pick_card(cards: Sequence[Card], last4: str | None) -> Card:
    """The card a bill is for: by its last four digits, or the sender's only card."""
    if last4 is not None:
        matches = [c for c in cards if c.last4 == last4]
    else:
        matches = list(cards)
    if len(matches) != 1:
        raise Unreadable("unknown_card")
    return matches[0]


def sync_bills(
    conn: Connection, mailbox: Mailbox, now: datetime, last_synced_at: datetime | None
) -> SyncReport:
    cards = list_cards(conn)
    by_sender: dict[str, list[Card]] = {}
    for card in cards:
        for sender in card.senders:
            by_sender.setdefault(sender, []).append(card)
    if not by_sender:
        return SyncReport("ok", 0, 0, 0)

    since = now - FIRST_LOOK_BACK if last_synced_at is None else last_synced_at - OVERLAP
    new = unread = seen = 0
    for message_id in mailbox.search(set(by_sender), since):
        fingerprint = email_hash(message_id)
        if was_seen(conn, fingerprint):
            seen += 1
            continue
        # Fetched first, then marked: if Gmail fails mid-sync, the email is tried again.
        raw = mailbox.fetch(message_id)
        mark_seen(conn, fingerprint)
        try:
            parsed = parse_email(raw)
        except Unreadable as error:  # too big to read at all
            sender, received_on = sender_of(raw)
            if sender in by_sender:
                add_unread(conn, sender=sender, received_on=received_on, reason=error.reason)
                unread += 1
            continue
        candidates = by_sender.get(parsed.sender)
        if not candidates:
            continue  # not from an approved sender: not ours to keep
        try:
            if not parsed.verified:
                raise Unreadable("sender_not_verified")
            figures = read_figures(parsed.text, parsed.received_on)
            card = pick_card(candidates, figures.last4)
            earlier = find_bill(conn, card.id, figures.due_date)
            if earlier is None:
                add_bill(
                    conn,
                    card_id=card.id,
                    figures=figures,
                    received_on=parsed.received_on,
                    source_hash=fingerprint,
                )
                new += 1
            elif (earlier.total_paise, earlier.minimum_paise) != (
                figures.total_paise,
                figures.minimum_paise,
            ):
                raise Unreadable("conflicts_with_earlier_bill")
            # Same figures: a reminder for a bill already stored. Nothing to add.
        except Unreadable as error:
            add_unread(
                conn, sender=parsed.sender, received_on=parsed.received_on, reason=error.reason
            )
            unread += 1
    return SyncReport("ok", new, unread, seen)


def sync_now(
    conn: Connection, open_mailbox: Callable[[Connection], Mailbox], now: datetime
) -> SyncReport:
    """Sync and record the outcome. An expired grant is marked for reconnecting, and the last
    sync time only moves forward when a sync finishes."""
    try:
        report = sync_bills(conn, open_mailbox(conn), now, last_synced(conn))
    except NotConnected:
        return SyncReport("not_connected", 0, 0, 0)
    except NeedsReconnect:
        mark_reconnect(conn)
        return SyncReport("needs_reconnect", 0, 0, 0)
    mark_synced(conn, now)
    return report
