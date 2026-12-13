import base64
from datetime import UTC, datetime

import pytest
from google.auth.exceptions import RefreshError

from paisa_pilot.cardbills.mailbox import GMAIL_API, GmailMailbox, ListMailbox, NeedsReconnect

SINCE = datetime(2026, 11, 1, tzinfo=UTC)


class FakeResponse:
    def __init__(self, status_code: int, body: dict) -> None:
        self.status_code = status_code
        self.body = body

    def json(self) -> dict:
        return self.body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeSession:
    def __init__(self, *responses) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, dict]] = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def test_gmail_search_query_and_pages():
    session = FakeSession(
        FakeResponse(200, {"messages": [{"id": "a1"}, {"id": "a2"}], "nextPageToken": "p2"}),
        FakeResponse(200, {"messages": [{"id": "a3"}]}),
    )
    ids = GmailMailbox(session).search({"b@y.example", "a@x.example"}, SINCE)
    assert ids == ["a1", "a2", "a3"]
    (url, first), (_, second) = session.calls
    assert url == GMAIL_API
    assert first["q"] == f"from:(a@x.example OR b@y.example) after:{int(SINCE.timestamp())}"
    assert "pageToken" not in first
    assert second["pageToken"] == "p2"


def test_gmail_search_without_since_and_empty_result():
    session = FakeSession(FakeResponse(200, {"resultSizeEstimate": 0}))
    assert GmailMailbox(session).search({"a@x.example"}, None) == []
    assert session.calls[0][1]["q"] == "from:(a@x.example)"


def test_gmail_fetch_decodes_raw():
    raw = b"From: a@x.example\r\n\r\nhello \xe2\x82\xb9"
    encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    session = FakeSession(FakeResponse(200, {"id": "a1", "raw": encoded}))
    assert GmailMailbox(session).fetch("a1") == raw
    url, params = session.calls[0]
    assert url == f"{GMAIL_API}/a1"
    assert params == {"format": "raw"}


def test_gmail_refuses_odd_message_ids():
    with pytest.raises(ValueError):
        GmailMailbox(FakeSession()).fetch("../../drafts")


def test_gmail_expired_grant():
    expired = FakeSession(RefreshError("invalid_grant: Token has been expired or revoked."))
    with pytest.raises(NeedsReconnect):
        GmailMailbox(expired).search({"a@x.example"}, SINCE)
    unauthorised = FakeSession(FakeResponse(401, {}))
    with pytest.raises(NeedsReconnect):
        GmailMailbox(unauthorised).fetch("a1")


def test_list_mailbox_filters_sender_and_date(email_bytes):
    mailbox = ListMailbox(
        {
            "old": email_bytes("x", date="Fri, 30 Oct 2026 09:00:00 +0530"),
            "new": email_bytes("x", date="Mon, 2 Nov 2026 09:00:00 +0530"),
            "other": email_bytes("x", sender="news@shop.example"),
        }
    )
    assert mailbox.search({"statements@hdfc-cards.example"}, SINCE) == ["new"]
    assert mailbox.search({"statements@hdfc-cards.example"}, None) == ["old", "new"]
    assert mailbox.fetch("new").startswith(b"Authentication-Results")
