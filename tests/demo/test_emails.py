from datetime import date, timedelta

import pytest

from paisa_pilot.cardbills.email import parse_email
from paisa_pilot.cardbills.errors import Unreadable
from paisa_pilot.cardbills.reader import BillFigures, read_figures
from paisa_pilot.demo.emails import REWARDS_ID, bill_emails, message_id
from paisa_pilot.demo.priya import generate

END = date(2026, 12, 20)
DATA = generate(END)
EMAILS = bill_emails(DATA)
CARDS = {c.label: c for c in DATA.cards}


def test_every_bill_has_an_email():
    assert len(EMAILS) == len(DATA.card_bills) + 1
    assert REWARDS_ID in EMAILS
    for bill in DATA.card_bills:
        assert message_id(bill) in EMAILS


def test_emails_read_back_exactly():
    for bill in DATA.card_bills:
        card = CARDS[bill.card_label]
        parsed = parse_email(EMAILS[message_id(bill)])
        assert parsed.verified is True
        assert parsed.sender == card.sender
        assert parsed.received_on == bill.statement_date
        assert read_figures(parsed.text, parsed.received_on) == BillFigures(
            card.last4,
            bill.statement_date,
            bill.due_date,
            bill.total_due_paise,
            bill.minimum_due_paise,
        )


def test_hdfc_plain_and_icici_html():
    for bill in DATA.card_bills:
        raw = EMAILS[message_id(bill)]
        kind = b"text/html" if bill.card_label.startswith("icici") else b"text/plain"
        assert kind in raw


def test_rewards_email_cannot_be_read():
    parsed = parse_email(EMAILS[REWARDS_ID])
    assert parsed.sender == CARDS["hdfc-millennia"].sender
    assert parsed.received_on == END - timedelta(days=2)
    with pytest.raises(Unreadable) as caught:
        read_figures(parsed.text, parsed.received_on)
    assert caught.value.reason == "no_bill_figures"


def test_senders_are_example_domains():
    assert all(c.sender.endswith(".example") for c in DATA.cards)
