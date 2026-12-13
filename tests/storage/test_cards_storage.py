from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from paisa_pilot.cardbills.reader import BillFigures
from paisa_pilot.cardbills.status import Card, StoredBill
from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.cards import (
    UnreadEmail,
    add_bill,
    add_card,
    add_unread,
    delete_card,
    delete_unread,
    email_hash,
    find_bill,
    list_bills,
    list_cards,
    list_unread,
    mark_seen,
)

pytestmark = pytest.mark.integration

SENDER = "statements@hdfc-cards.example"
FIGURES = BillFigures("4821", date(2026, 11, 12), date(2026, 12, 2), 1_845_000, 92_000)


def hdfc(conn, label="hdfc-millennia", last4="4821") -> Card:
    return add_card(
        conn, label=label, issuer="hdfc", last4=last4, senders=[SENDER], payee_match="HDFC"
    )


def test_card_round_trip(conn):
    wipe(conn)
    card = hdfc(conn)
    assert card == Card(card.id, "hdfc-millennia", "hdfc", "4821", (SENDER,), "HDFC")
    assert list_cards(conn) == [card]
    assert delete_card(conn, "hdfc-millennia") is True
    assert delete_card(conn, "hdfc-millennia") is False
    assert list_cards(conn) == []


@pytest.mark.parametrize(
    "label, last4",
    [("hdfc-millennia", "9999"), ("hdfc-other", "4821"), ("hdfc-bad", "12a4"), ("x", "123")],
)
def test_card_refusals(conn, label, last4):
    wipe(conn)
    hdfc(conn)
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            hdfc(conn, label=label, last4=last4)


def test_bill_round_trip(conn):
    wipe(conn)
    card = hdfc(conn)
    bill_id = add_bill(
        conn, card_id=card.id, figures=FIGURES, received_on=date(2026, 11, 12), source_hash="a"
    )
    expected = StoredBill(
        bill_id, card.id, date(2026, 11, 12), date(2026, 12, 2), 1_845_000, 92_000,
        date(2026, 11, 12),
    )  # fmt: skip
    assert list_bills(conn) == [expected]
    assert find_bill(conn, card.id, date(2026, 12, 2)) == expected
    assert find_bill(conn, card.id, date(2026, 12, 3)) is None


def test_missing_statement_date_is_the_email_date(conn):
    wipe(conn)
    card = hdfc(conn)
    figures = BillFigures(None, None, date(2026, 12, 20), 249_900, None)
    add_bill(
        conn, card_id=card.id, figures=figures, received_on=date(2026, 11, 30), source_hash="a"
    )
    assert list_bills(conn)[0].statement_date == date(2026, 11, 30)


def test_bill_rules(conn):
    wipe(conn)
    card = hdfc(conn)
    add_bill(
        conn, card_id=card.id, figures=FIGURES, received_on=date(2026, 11, 12), source_hash="a"
    )
    bad = [
        FIGURES,  # same card and due date
        BillFigures(None, None, date(2026, 12, 9), 100_00, 200_00),  # minimum above total
        BillFigures(None, None, date(2026, 12, 9), -1, None),  # negative total
    ]
    for figures in bad:
        with pytest.raises(IntegrityError):
            with conn.begin_nested():
                add_bill(
                    conn,
                    card_id=card.id,
                    figures=figures,
                    received_on=date(2026, 11, 12),
                    source_hash="b",
                )


def test_deleting_a_card_deletes_its_bills(conn):
    wipe(conn)
    card = hdfc(conn)
    add_bill(
        conn, card_id=card.id, figures=FIGURES, received_on=date(2026, 11, 12), source_hash="a"
    )
    delete_card(conn, card.label)
    assert list_bills(conn) == []


def test_seen_once(conn):
    wipe(conn)
    digest = email_hash("18c2a9f00d1e2b3c")
    assert len(digest) == 64
    assert "18c2a9f00d1e2b3c" not in digest
    assert mark_seen(conn, digest) is True
    assert mark_seen(conn, digest) is False


def test_unread_round_trip(conn):
    wipe(conn)
    add_unread(conn, sender=SENDER, received_on=date(2026, 12, 9), reason="no_bill_figures")
    [row] = list_unread(conn)
    assert row == UnreadEmail(row.id, SENDER, date(2026, 12, 9), "no_bill_figures")
    assert delete_unread(conn, row.id) is True
    assert delete_unread(conn, row.id) is False
    with pytest.raises(IntegrityError):
        with conn.begin_nested():
            add_unread(conn, sender=SENDER, received_on=date(2026, 12, 9), reason="gossip")
