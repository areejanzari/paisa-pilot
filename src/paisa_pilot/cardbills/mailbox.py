import base64
import email
import email.policy
import re
from collections.abc import Collection, Mapping
from datetime import datetime
from email.utils import parseaddr, parsedate_to_datetime
from typing import Protocol

from google.auth.exceptions import RefreshError
from sqlalchemy import Connection

from paisa_pilot.cardbills.email import IST
from paisa_pilot.storage.tokens import TokenCipher, load_token

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
MAX_IDS = 500  # one sync never asks for more than this many emails
TIMEOUT_SECONDS = 30
MESSAGE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class NeedsReconnect(Exception):
    """Google refused the stored grant: in Testing mode it lapses after 7 days."""


class NotConnected(Exception):
    """Gmail was never connected on this install."""


class Mailbox(Protocol):
    def search(self, senders: Collection[str], since: datetime | None) -> list[str]:
        """Ids of emails from these senders, newer than `since`."""
        ...

    def fetch(self, message_id: str) -> bytes:
        """One email, as raw bytes."""
        ...


class ListMailbox:
    """A fixed set of emails, by id: the demo's, and the tests'."""

    def __init__(self, messages: Mapping[str, bytes]) -> None:
        self.messages = dict(messages)

    def search(self, senders: Collection[str], since: datetime | None) -> list[str]:
        wanted = {s.lower() for s in senders}
        found = []
        for message_id, raw in self.messages.items():
            headers = email.message_from_bytes(raw, policy=email.policy.default)
            if parseaddr(str(headers.get("From", "")))[1].lower() not in wanted:
                continue
            if since is not None:
                sent = parsedate_to_datetime(str(headers["Date"]))
                if sent.tzinfo is None:
                    sent = sent.replace(tzinfo=IST)
                if sent < since:
                    continue
            found.append(message_id)
        return found

    def fetch(self, message_id: str) -> bytes:
        return self.messages[message_id]


class GmailMailbox:
    """Gmail's REST API through an authorised session (google.auth's AuthorizedSession)."""

    def __init__(self, session) -> None:
        self.session = session

    def _get(self, url: str, params: dict) -> dict:
        try:
            response = self.session.get(url, params=params, timeout=TIMEOUT_SECONDS)
        except RefreshError as error:
            raise NeedsReconnect("Google refused the stored Gmail grant") from error
        if response.status_code == 401:
            raise NeedsReconnect("Google refused the stored Gmail grant")
        response.raise_for_status()
        return response.json()

    def search(self, senders: Collection[str], since: datetime | None) -> list[str]:
        query = "from:(" + " OR ".join(sorted(senders)) + ")"
        if since is not None:
            query += f" after:{int(since.timestamp())}"
        ids: list[str] = []
        page_token = None
        while len(ids) < MAX_IDS:
            params = {"q": query, "maxResults": 100}
            if page_token:
                params["pageToken"] = page_token
            page = self._get(GMAIL_API, params)
            ids += [m["id"] for m in page.get("messages", [])]
            page_token = page.get("nextPageToken")
            if not page_token:
                break
        return ids[:MAX_IDS]

    def fetch(self, message_id: str) -> bytes:
        if not MESSAGE_ID.match(message_id):
            raise ValueError("not a Gmail message id")
        page = self._get(f"{GMAIL_API}/{message_id}", {"format": "raw"})
        raw = page["raw"]
        return base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))


def gmail_mailbox(conn: Connection, cipher: TokenCipher) -> GmailMailbox:
    """Gmail, signed in with the stored grant."""
    token = load_token(conn, cipher)
    if token is None:
        raise NotConnected("run uv run gmail-connect first")
    if token.needs_reconnect:
        raise NeedsReconnect("run uv run gmail-connect again")
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials

    credentials = Credentials.from_authorized_user_info(token.info, SCOPES)
    return GmailMailbox(AuthorizedSession(credentials))
