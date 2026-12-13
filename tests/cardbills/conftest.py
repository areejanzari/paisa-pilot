"""Helpers for building bill emails in tests. Every email here is invented."""

from email.message import EmailMessage
from itertools import count
from pathlib import Path

import pytest

from paisa_pilot.insights.data import Txn

_ids = count(1)


def make_txn(day, rupees, category, *, narration="UPI/DR/1/SHOP", account="a", direction="debit"):
    """The same row builder as tests/insights/conftest.py (test folders aren't packages)."""
    return Txn(next(_ids), account, day, direction, round(rupees * 100), narration, category)


FIXTURES = Path(__file__).parent.parent / "fixtures" / "emails"
PASS = "pass"  # Gmail's header saying DMARC passed for the sender's own domain


def make_email(
    body: str,
    *,
    html: bool = False,
    auth: str | None = PASS,
    sender: str = "statements@hdfc-cards.example",
    date: str = "Thu, 12 Nov 2026 09:00:00 +0530",
    attachments: tuple[tuple[str, str, bytes], ...] = (),
) -> bytes:
    """A raw email. `attachments` are (filename, mime type, bytes)."""
    msg = EmailMessage()
    if auth == PASS:
        domain = sender.rpartition("@")[2]
        auth = f"mx.google.com; dkim=pass header.i=@{domain}; dmarc=pass header.from={domain}"
    if auth is not None:
        msg["Authentication-Results"] = auth
    msg["From"] = f"Card Team <{sender}>"
    msg["To"] = "customer@mail.example"
    msg["Subject"] = "Your statement"
    msg["Date"] = date
    msg.set_content(body, subtype="html" if html else "plain")
    for filename, mime, data in attachments:
        maintype, subtype = mime.split("/", 1)
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    return bytes(msg)


@pytest.fixture
def email_bytes():
    """email_bytes(body, html=..., auth=..., sender=..., date=..., attachments=...) -> bytes."""
    return make_email


@pytest.fixture
def txn():
    """txn(day, rupees, category, narration=..., account=..., direction=...) -> Txn."""
    return make_txn


@pytest.fixture
def golden():
    """golden("hdfc") -> the raw bytes of tests/fixtures/emails/hdfc.eml."""
    return lambda name: (FIXTURES / f"{name}.eml").read_bytes()
