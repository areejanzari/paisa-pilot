from datetime import date, timedelta

import pytest

from paisa_pilot.categoriser import Category
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.parsers.bank.models import Direction, StatementSummary, Transaction
from paisa_pilot.parsers.bank.statement import StatementResult, Status
from paisa_pilot.storage.preferences import UserSettings, save_settings
from paisa_pilot.storage.repository import save_statement

YESTERDAY = date.today() - timedelta(days=1)


@pytest.mark.integration
def test_meta_empty(client, conn):
    wipe(conn)  # rolled back after the test
    body = client.get("/meta").json()
    assert body["has_data"] is False
    assert body["data_up_to"] is None
    assert body["days_old"] is None
    assert body["stale"] is False
    assert body["accounts"] == []


@pytest.mark.integration
def test_meta_priya(client, conn):
    wipe(conn)
    seed_demo(conn, generate(YESTERDAY))
    body = client.get("/meta").json()
    assert body["has_data"] is True
    assert body["data_up_to"] == YESTERDAY.isoformat()
    assert body["days_old"] == 1
    assert body["stale"] is False
    assert body["accounts"]
    assert "food" in body["categories"]
    assert body["categories"] == [c.value for c in Category]
    assert body["small_purchase_limit_rupees"] == "500.00"


@pytest.mark.integration
def test_meta_mode_comes_from_the_app(client, conn):
    wipe(conn)
    assert client.get("/meta").json()["mode"] == client.app.state.mode


def _statement(conn, account: str, start: date, end: date) -> None:
    """One verified statement for `account` covering start..end, with one payment on `end`."""
    row = Transaction(
        txn_date=end, narration="UPI/SHOP", direction=Direction.DEBIT, amount_paise=10_000
    )
    result = StatementResult(
        status=Status.VERIFIED,
        transactions=[row],
        summary=StatementSummary(),
        period=(start, end),
    )
    save_statement(conn, account, account.ljust(64, "0"), result)


@pytest.mark.integration
def test_meta_follows_the_oldest_liquid_account_like_the_calendar(client, conn):
    """Section 7.4: the savings account is weeks behind the card, so the data only reaches
    the savings account's last day, and that is stale."""
    wipe(conn)  # rolled back after the test
    old = YESTERDAY - timedelta(days=40)
    _statement(conn, "savings", old - timedelta(days=29), old)
    _statement(conn, "card", YESTERDAY - timedelta(days=29), YESTERDAY)
    save_settings(conn, UserSettings(liquid_accounts=["savings"], stale_data_days=10))
    body = client.get("/meta").json()
    assert body["data_up_to"] == old.isoformat()
    assert body["days_old"] == 41
    assert body["stale"] is True
    calendar = client.get(f"/insights/calendar/{old:%Y-%m}").json()
    assert calendar["data_to"] == body["data_up_to"]


@pytest.mark.integration
def test_meta_with_no_liquid_accounts_set_uses_every_account(client, conn):
    wipe(conn)
    old = YESTERDAY - timedelta(days=40)
    _statement(conn, "savings", old - timedelta(days=29), old)
    _statement(conn, "card", YESTERDAY - timedelta(days=29), YESTERDAY)
    body = client.get("/meta").json()
    assert body["data_up_to"] == old.isoformat()
    assert body["stale"] is True
