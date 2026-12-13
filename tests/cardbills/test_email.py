from datetime import date

import pytest

from paisa_pilot.cardbills.email import MAX_EMAIL_BYTES, html_to_text, parse_email
from paisa_pilot.cardbills.errors import Unreadable


def test_sender_is_lower_cased(golden):
    assert parse_email(golden("hdfc")).sender == "statements@hdfc-cards.example"


def test_html_is_turned_into_text():
    text = html_to_text(
        "<table><tr><td>Total Amount Due</td><td>&#8377; 6,210.50</td></tr></table>"
        "<script>var x = 'Rs. 1.00';</script><style>td {}</style><p>Thanks</p>"
    )
    assert text == "Total Amount Due ₹ 6,210.50 Thanks"


def test_html_body_is_read_when_no_plain_part(golden):
    text = parse_email(golden("sbi")).text
    assert "Total Amount Due ₹ 6,210.50" in text
    assert "Rs. 1.00" not in text


def test_plain_part_wins_over_html(golden):
    text = parse_email(golden("icici")).text
    assert "INR 12,000" in text
    assert "99,999" not in text


def test_received_on_is_ist(email_bytes):
    raw = email_bytes("hello", date="Tue, 1 Dec 2026 20:00:00 +0000")
    assert parse_email(raw).received_on == date(2026, 12, 2)


def test_gmail_verified(email_bytes):
    assert parse_email(email_bytes("hi")).verified is True
    failed = "mx.google.com; dkim=fail; dmarc=fail (p=REJECT) header.from=hdfc-cards.example"
    assert parse_email(email_bytes("hi", auth=failed)).verified is False
    assert parse_email(email_bytes("hi", auth=None)).verified is False


def test_header_not_from_gmail_is_not_trusted(email_bytes):
    raw = email_bytes("hi", auth="mail.attacker.example; dmarc=pass")
    assert parse_email(raw).verified is False


def test_forged_pass_below_gmail_fail(email_bytes):
    raw = email_bytes("hi", auth="mx.google.com; dmarc=fail header.from=hdfc-cards.example")
    # A forger can add their own header lower down; Gmail's own is always on top.
    raw = raw.replace(b"From:", b"Authentication-Results: mx.google.com; dmarc=pass\nFrom:", 1)
    assert parse_email(raw).verified is False


def test_attachments_are_ignored(email_bytes):
    raw = email_bytes(
        "Your statement is attached.",
        attachments=(("bill.pdf", "application/pdf", b"%PDF-1.4 Total Amount Due Rs. 5.00"),),
    )
    parsed = parse_email(raw)
    assert parsed.text == "Your statement is attached."


def test_too_large_email():
    with pytest.raises(Unreadable) as caught:
        parse_email(b"x" * (MAX_EMAIL_BYTES + 1))
    assert caught.value.reason == "too_large"


@pytest.mark.parametrize(
    "auth",
    [
        # the sender picks its own envelope address, and Gmail copies it into its header
        "mx.google.com; spf=pass smtp.mailfrom=x.dmarc=pass@evil.example; "
        "dmarc=fail (p=NONE) header.from=hdfc-cards.example",
        "mx.google.com; spf=pass (domain of dmarc=pass@evil.example) smtp.mailfrom=a@b.example; "
        "dmarc=fail header.from=hdfc-cards.example",
        # DMARC passed, but for another domain than the From address
        "mx.google.com; dmarc=pass (p=REJECT) header.from=evil.example",
    ],
)
def test_dmarc_pass_must_be_gmails_own_verdict_for_the_sender(email_bytes, auth):
    assert parse_email(email_bytes("Total Amount Due: Rs. 1", auth=auth)).verified is False
