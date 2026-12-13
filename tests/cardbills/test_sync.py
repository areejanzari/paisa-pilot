from datetime import UTC, date, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text

from paisa_pilot.cardbills.mailbox import ListMailbox, NeedsReconnect, NotConnected
from paisa_pilot.cardbills.sync import SyncReport, sync_bills, sync_now
from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.cards import add_card, list_bills, list_unread
from paisa_pilot.storage.schema import seen_emails
from paisa_pilot.storage.tokens import (
    TokenCipher,
    last_synced,
    load_token,
    mark_synced,
    save_token,
)

pytestmark = pytest.mark.integration

HDFC = "statements@hdfc-cards.example"
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
BILL = (
    "Your card ending {last4} statement. Statement Date: 12/11/2026 "
    "Total Amount Due: Rs. {total} Minimum Amount Due: Rs. 920.00 Payment Due Date: 02/12/2026"
)


def bill(email_bytes, last4="4821", total="18,450.00", **kwargs) -> bytes:
    return email_bytes(BILL.format(last4=last4, total=total), **kwargs)


def card(conn, label="hdfc-millennia", last4="4821", issuer="hdfc", senders=(HDFC,)):
    return add_card(
        conn, label=label, issuer=issuer, last4=last4, senders=list(senders), payee_match="HDFC"
    )


class CountingMailbox(ListMailbox):
    def __init__(self, messages) -> None:
        super().__init__(messages)
        self.fetched: list[str] = []

    def fetch(self, message_id: str) -> bytes:
        self.fetched.append(message_id)
        return super().fetch(message_id)


class BrokenMailbox:
    def search(self, senders, since):
        raise NeedsReconnect("invalid_grant")

    def fetch(self, message_id):
        raise AssertionError("not reached")


def test_no_cards_reads_nothing(conn, email_bytes):
    wipe(conn)
    mailbox = CountingMailbox({"m1": bill(email_bytes)})
    assert sync_bills(conn, mailbox, NOW, None) == SyncReport("ok", 0, 0, 0)
    assert mailbox.fetched == []


def test_sync_twice_reads_once(conn, email_bytes):
    wipe(conn)
    card(conn)
    mailbox = CountingMailbox({"m1": bill(email_bytes)})
    assert sync_bills(conn, mailbox, NOW, None) == SyncReport("ok", 1, 0, 0)
    assert sync_bills(conn, mailbox, NOW, None) == SyncReport("ok", 0, 0, 1)
    assert mailbox.fetched == ["m1"]  # the second sync never downloads it again
    [stored] = list_bills(conn)
    assert (stored.total_paise, stored.minimum_paise) == (1_845_000, 92_000)
    assert stored.due_date == date(2026, 12, 2)
    # Only the fingerprint is kept, never the message id itself.
    assert conn.execute(select(seen_emails.c.source_hash)).scalars().all() != ["m1"]


def test_search_looks_back_from_last_sync(conn, email_bytes):
    wipe(conn)
    card(conn)
    seen = []

    class Recording(ListMailbox):
        def search(self, senders, since):
            seen.append(since)
            return super().search(senders, since)

    sync_bills(conn, Recording({}), NOW, None)
    sync_bills(conn, Recording({}), NOW, NOW)
    assert seen == [NOW - timedelta(days=90), NOW - timedelta(days=1)]


def test_sync_unread_reasons(conn, email_bytes):
    wipe(conn)
    card(conn)
    marker = "ZEBRA-MARKER"
    mailbox = ListMailbox(
        {
            "forged": bill(email_bytes, auth="mx.google.com; dmarc=fail"),
            "promo": email_bytes(f"{marker} You have 1,250 reward points to redeem!"),
            "stranger": bill(email_bytes, last4="9999"),
            "unapproved": bill(email_bytes, sender="offers@shop.example"),
        }
    )
    report = sync_bills(conn, mailbox, NOW, None)
    assert report == SyncReport("ok", 0, 3, 0)
    assert sorted(u.reason for u in list_unread(conn)) == [
        "no_bill_figures",
        "sender_not_verified",
        "unknown_card",
    ]
    assert {u.sender for u in list_unread(conn)} == {HDFC}
    for table in ("cards", "card_bills", "unread_emails", "seen_emails"):
        rows = conn.execute(text(f"SELECT row_to_json(t)::text FROM {table} t")).scalars().all()
        assert not any(marker in row or "Your statement" in row for row in rows)


def test_reminder_for_same_bill(conn, email_bytes):
    wipe(conn)
    card(conn)
    sync_bills(conn, ListMailbox({"m1": bill(email_bytes)}), NOW, None)
    same = ListMailbox({"m2": bill(email_bytes)})
    assert sync_bills(conn, same, NOW, None) == SyncReport("ok", 0, 0, 0)
    changed = ListMailbox({"m3": bill(email_bytes, total="18,000.00")})
    assert sync_bills(conn, changed, NOW, None) == SyncReport("ok", 0, 1, 0)
    assert len(list_bills(conn)) == 1
    assert list_unread(conn)[0].reason == "conflicts_with_earlier_bill"


def test_card_chosen_by_digits(conn, email_bytes):
    wipe(conn)
    icici = "statements@icici-cards.example"
    first = card(conn, label="icici-amazon", last4="3307", issuer="icici", senders=(icici,))
    card(conn, label="icici-coral", last4="5510", issuer="icici", senders=(icici,))
    mailbox = ListMailbox(
        {
            "named": bill(email_bytes, last4="3307", sender=icici),
            "unnamed": email_bytes(
                BILL.format(last4="", total="18,450.00").replace("ending ", ""), sender=icici
            ),
        }
    )
    assert sync_bills(conn, mailbox, NOW, None) == SyncReport("ok", 1, 1, 0)
    assert [b.card_id for b in list_bills(conn)] == [first.id]
    assert list_unread(conn)[0].reason == "unknown_card"


def test_one_card_needs_no_digits(conn, email_bytes):
    wipe(conn)
    card(conn)
    unnamed = email_bytes(BILL.format(last4="", total="18,450.00").replace("ending ", ""))
    assert sync_bills(conn, ListMailbox({"m1": unnamed}), NOW, None).new_bills == 1


def test_sync_now_states(conn, email_bytes):
    wipe(conn)
    card(conn)
    cipher = TokenCipher(Fernet.generate_key())

    def not_connected(_):
        raise NotConnected

    assert sync_now(conn, not_connected, NOW).status == "not_connected"

    save_token(conn, {"refresh_token": "r-1"}, cipher, NOW)
    report = sync_now(conn, lambda _: ListMailbox({"m1": bill(email_bytes)}), NOW)
    assert report == SyncReport("ok", 1, 0, 0)
    assert last_synced(conn) == NOW


def test_email_cut_off_mid_sync_is_tried_again(conn, email_bytes):
    wipe(conn)
    card(conn)

    class CutOff(ListMailbox):
        def fetch(self, message_id):
            raise NeedsReconnect("invalid_grant")

    messages = {"m1": bill(email_bytes)}
    assert sync_now(conn, lambda _: CutOff(messages), NOW).status == "needs_reconnect"
    assert sync_bills(conn, ListMailbox(messages), NOW, None).new_bills == 1


def test_needs_reconnect_keeps_last_sync(conn):
    wipe(conn)
    card(conn)
    cipher = TokenCipher(Fernet.generate_key())
    save_token(conn, {"refresh_token": "r-1"}, cipher, NOW)
    mark_synced(conn, NOW)
    later = NOW + timedelta(days=8)
    assert sync_now(conn, lambda _: BrokenMailbox(), later).status == "needs_reconnect"
    token = load_token(conn, cipher)
    assert token.needs_reconnect is True
    assert token.last_synced_at == NOW


def test_a_card_added_later_gets_its_earlier_bill(conn, email_bytes):
    """Its statement email came before the last sync: adding the card must look back again."""
    wipe(conn)
    card(conn)
    save_token(conn, {"refresh_token": "r-1"}, TokenCipher(Fernet.generate_key()), NOW)
    icici = "statements@icici-cards.example"
    messages = {
        "hdfc": bill(email_bytes),  # dated 12 Nov, NOW is 20 Nov
        "icici": bill(email_bytes, last4="3307", sender=icici),
    }
    assert sync_now(conn, lambda _: ListMailbox(messages), NOW).new_bills == 1

    card(conn, label="icici-amazon", last4="3307", issuer="icici", senders=(icici,))
    later = NOW + timedelta(days=3)
    report = sync_now(conn, lambda _: ListMailbox(messages), later)
    assert (report.new_bills, report.already_seen) == (1, 1)
    assert last_synced(conn) == later
