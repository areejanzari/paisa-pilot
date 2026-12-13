import email
import email.policy
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

from paisa_pilot.cardbills.errors import Unreadable

IST = timezone(timedelta(hours=5, minutes=30))  
MAX_EMAIL_BYTES = 25 * 1024 * 1024  # Gmail's own limit
GMAIL = "mx.google.com"


@dataclass(frozen=True)
class ParsedEmail:
    sender: str  # lower-cased address from From
    received_on: date  # the Date header, in India's time zone
    verified: bool  # Gmail checked the sender's domain (DMARC pass)
    text: str  # the body as plain text, whitespace collapsed; attachments ignored


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


class _TextOnly(HTMLParser):
    """Keeps the visible text. Scripts and styles are dropped; every tag becomes a space, so
    table cells don't run together."""

    SKIP = {"script", "style"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.SKIP:
            self.skipping += 1
        self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP:
            self.skipping = max(0, self.skipping - 1)
        self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.skipping:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextOnly()
    parser.feed(html)
    parser.close()
    return collapse("".join(parser.parts))


def _without_comments(text: str) -> str:
    """Drop (comments), innermost first: a sender can get its own words into them."""
    while (stripped := re.sub(r"\([^()]*\)", " ", text)) != text:
        text = stripped
    return text


def gmail_verified(msg: EmailMessage) -> bool:
    """Gmail puts its own Authentication-Results header on top; a sender can add more below,
    so only the first one counts, and only if Gmail wrote it. Its DMARC verdict must be a
    pass for the very domain in the From address."""
    headers = msg.get_all("Authentication-Results") or []
    if not headers:
        return False
    parts = [p.split() for p in _without_comments(str(headers[0])).lower().split(";")]
    if parts[0] != [GMAIL]:
        return False
    domain = parseaddr(str(msg.get("From", "")))[1].lower().rpartition("@")[2]
    verdicts = [p for p in parts[1:] if p and p[0].startswith("dmarc=")]
    return (
        len(verdicts) == 1
        and verdicts[0][0] == "dmarc=pass"
        and bool(domain)
        and f"header.from={domain}" in verdicts[0][1:]
    )


def _received_on(msg: EmailMessage) -> date:
    """The Date header in India's time zone. Without a usable one, the day it was read."""
    try:
        sent = parsedate_to_datetime(str(msg["Date"]))
    except (TypeError, ValueError):
        return datetime.now(IST).date()
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=IST)
    return sent.astimezone(IST).date()


def _body_text(msg: EmailMessage) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, ValueError):  # an unknown charset or broken encoding
        return ""
    if not isinstance(content, str):
        return ""
    return html_to_text(content) if part.get_content_subtype() == "html" else collapse(content)


def parse_email(raw: bytes) -> ParsedEmail:
    if len(raw) > MAX_EMAIL_BYTES:
        raise Unreadable("too_large")
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    return ParsedEmail(
        sender=parseaddr(str(msg.get("From", "")))[1].lower(),
        received_on=_received_on(msg),
        verified=gmail_verified(msg),
        text=_body_text(msg),
    )


def sender_of(raw: bytes) -> tuple[str, date]:
    """Just the sender and date, from the headers: for an email too big to read whole."""
    msg = email.message_from_bytes(raw[:65536], policy=email.policy.default)
    return parseaddr(str(msg.get("From", "")))[1].lower(), _received_on(msg)
