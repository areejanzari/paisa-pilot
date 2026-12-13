from datetime import UTC, date, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from paisa_pilot.api import create_app
from paisa_pilot.api.deps import get_conn, get_open_mailbox
from paisa_pilot.cardbills.mailbox import ListMailbox, NeedsReconnect, NotConnected
from paisa_pilot.demo.emails import bill_emails
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.storage.tokens import TokenCipher, save_token

pytestmark = pytest.mark.integration

YESTERDAY = date.today() - timedelta(days=1)
HDFC = {
    "label": "HDFC-Millennia",
    "issuer": "hdfc",
    "last4": "4821",
    "senders": [" Statements@HDFC-cards.example "],
}


@pytest.fixture
def priya_db(conn):
    wipe(conn)
    seed_demo(conn, generate(YESTERDAY))
    return conn


def no_paise(value):
    if isinstance(value, dict):
        return all(not key.endswith("_paise") and no_paise(v) for key, v in value.items())
    if isinstance(value, list):
        return all(no_paise(v) for v in value)
    return True


def with_mailbox(client, opener):
    client.app.dependency_overrides[get_open_mailbox] = lambda: opener


def test_issuers(client):
    body = client.get("/cards/issuers").json()
    assert [i["key"] for i in body] == ["hdfc", "sbi", "icici", "axis", "other"]
    assert body[0] == {"key": "hdfc", "name": "HDFC Bank", "payee_match": "HDFC"}


def test_card_routes(client, conn):
    wipe(conn)
    response = client.post("/cards", json=HDFC)
    assert response.status_code == 201
    card = response.json()
    assert card["label"] == "hdfc-millennia"
    assert card["senders"] == ["statements@hdfc-cards.example"]
    assert card["payee_match"] == "HDFC"
    assert client.get("/cards").json() == [card]

    assert client.post("/cards", json=HDFC).status_code == 409
    assert client.post("/cards", json={**HDFC, "label": "other-name"}).status_code == 409
    assert client.delete("/cards/hdfc-millennia").status_code == 204
    assert client.delete("/cards/hdfc-millennia").status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"issuer": "nope"},
        {"last4": "12345"},
        {"last4": "12a4"},
        {"last4": "١٢٣٤"},  # Arabic-Indic digits are digits to Python, not to the database
        {"label": "!!"},
        {"senders": []},
        {"senders": ["not-an-address"]},
        {"senders": [f"a{i}@x.example" for i in range(6)]},
        {"payee_match": "H"},
        {"payee_match": "HDFC; DROP"},
        {"issuer": "other"},  # another bank needs its payment word
        {"extra": "field"},
    ],
)
def test_card_refusals(client, conn, change):
    wipe(conn)
    assert client.post("/cards", json={**HDFC, **change}).status_code == 422


def test_other_issuer_with_word(client, conn):
    wipe(conn)
    body = {**HDFC, "issuer": "other", "payee_match": " kotak  card "}
    response = client.post("/cards", json=body)
    assert response.status_code == 201
    assert response.json()["payee_match"] == "KOTAK CARD"


def test_bills_on_priya(client, priya_db):
    body = client.get("/bills").json()
    assert body["gmail"]["status"] == "not_connected"  # the test app runs in real mode
    assert body["data_up_to"] == YESTERDAY.isoformat()
    assert body["bills"]
    assert {b["status"] for b in body["bills"]} <= {"due", "paid_seen", "past_due", "nothing_due"}
    assert [u["reason"] for u in body["unread"]] == ["no_bill_figures"]
    assert no_paise(body)
    assert "total_rupees" in body["bills"][0]


def test_bills_in_demo_mode(conn):
    from fastapi.testclient import TestClient

    app = create_app("demo")
    app.dependency_overrides[get_conn] = lambda: conn
    wipe(conn)
    seed_demo(conn, generate(YESTERDAY))
    with TestClient(app) as demo:
        assert demo.get("/bills").json()["gmail"]["status"] == "demo"
        report = demo.post("/bills/sync").json()  # Priya's own emails, all read at reset
        assert (report["status"], report["new_bills"], report["unread"]) == ("ok", 0, 0)
        assert report["already_seen"] > 0


def test_sync_route_states(client, conn):
    wipe(conn)
    client.post("/cards", json=HDFC)

    def not_connected(_):
        raise NotConnected

    with_mailbox(client, not_connected)
    assert client.post("/bills/sync").json()["status"] == "not_connected"

    save_token(
        conn, {"refresh_token": "r-1"}, TokenCipher(Fernet.generate_key()), datetime.now(UTC)
    )
    assert client.get("/bills").json()["gmail"]["status"] == "connected"

    def expired(_):
        raise NeedsReconnect

    with_mailbox(client, expired)
    assert client.post("/bills/sync").json()["status"] == "needs_reconnect"
    gmail = client.get("/bills").json()["gmail"]
    assert gmail["status"] == "needs_reconnect"
    assert gmail["reconnect_by"] is not None


def test_second_sync_adds_nothing(client, priya_db):
    emails = bill_emails(generate(YESTERDAY))
    with_mailbox(client, lambda _: ListMailbox(emails))
    report = client.post("/bills/sync").json()
    assert report["status"] == "ok"
    assert report["new_bills"] == 0


def test_dismiss_unread(client, priya_db):
    [unread] = client.get("/bills").json()["unread"]
    assert client.delete(f"/bills/unread/{unread['id']}").status_code == 204
    assert client.delete(f"/bills/unread/{unread['id']}").status_code == 404
    assert client.get("/bills").json()["unread"] == []


def test_forecast_tracks_card_bills(client, priya_db):
    body = client.get("/insights/forecast").json()
    assert body["card_bills_tracked"] is True
