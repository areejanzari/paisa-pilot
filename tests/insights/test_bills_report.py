from datetime import date, timedelta

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.insights.reports import bills_now, forecast_now

pytestmark = pytest.mark.integration

END = date(2026, 12, 11)
TODAY = END + timedelta(days=1)
DATA = generate(END)


@pytest.fixture
def priya_db(conn):
    wipe(conn)
    seed_demo(conn, DATA)
    return conn


def test_bills_on_priya(priya_db):
    report = bills_now(priya_db, TODAY)
    by_due = {(b.card, b.due_date): b for b in report.bills}

    hdfc_nov = by_due[("hdfc-millennia", date(2026, 12, 2))]
    assert hdfc_nov.status == "paid_seen"
    assert hdfc_nov.paid_on == date(2026, 11, 29)
    icici_nov = by_due[("icici-amazon-pay", date(2026, 12, 17))]
    assert (icici_nov.status, icici_nov.days_left) == ("due", 5)

    assert all(b.due_date >= TODAY - timedelta(days=60) for b in report.bills)
    assert [u.reason for u in report.unread] == ["no_bill_figures"]
    assert len(report.cards) == 2
    assert report.data_up_to == END


def test_forecast_takes_unpaid_bills(priya_db):
    icici = next(b for b in DATA.card_bills if b.due_date == date(2026, 12, 17))
    result = forecast_now(priya_db, TODAY)
    assert result.card_bills_tracked is True
    assert [(b.card, b.due_date) for b in result.card_bills] == [
        ("icici-amazon-pay", date(2026, 12, 17))
    ]
    assert result.card_bills_paise == icici.total_due_paise
    assert result.forecast_paise == (
        result.balance_paise - result.expected_paise - result.card_bills_paise
    )


def test_no_cards_means_bills_not_tracked(conn):
    from paisa_pilot.storage.cards import delete_card

    wipe(conn)
    seed_demo(conn, DATA)
    for card in DATA.cards:
        delete_card(conn, card.label)
    result = forecast_now(conn, TODAY)
    assert (result.card_bills_tracked, result.card_bills) == (False, ())
    assert bills_now(conn, TODAY).bills == ()
