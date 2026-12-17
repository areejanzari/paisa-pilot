from datetime import date

from paisa_pilot.cardbills.status import BillStatus
from paisa_pilot.insights.calendar import month_calendar
from paisa_pilot.insights.recurring import Recurring

NOV = date(2026, 11, 1)
DATA_TO = date(2026, 11, 10)
TODAY = date(2026, 11, 11)


def bill(due, status="due", total=1_234_500):
    return BillStatus(1, "HDFC card", "HDFC", "1234", date(2026, 10, 25), due, total, None,
                      status, None, None, 0)  # fmt: skip


def regular(name, next_date, *, active=True, category="bills", paise=49_900):
    return Recurring(
        payee_key=f"debit:{name}",
        name=name,
        account="a",
        category=category,
        cadence="monthly",
        charges=3,
        first_date=date(2026, 8, 1),
        last_date=date(2026, 10, 20),
        median_paise=paise,
        latest_paise=paise,
        monthly_paise=paise,
        usual_day=next_date.day,
        next_date=next_date,
        active=active,
        price_rise=None,
    )


def build(txns, *, data_to=DATA_TO, count_cards=True, bills=(), recurring=(), salary_date=None):
    return month_calendar(txns, NOV, data_to, TODAY, count_cards, bills, recurring, salary_date)


def day_of(cal, d):
    return next(x for x in cal.days if x.day == d)


def test_spent_per_day_and_blank_after_data_to(txn):
    cal = build([txn(date(2026, 11, 3), 300, "food"), txn(date(2026, 11, 3), 200, "food")])
    third = day_of(cal, date(2026, 11, 3))
    assert (third.spent_paise, third.payments) == (50_000, 2)
    after = day_of(cal, date(2026, 11, 11))
    assert (after.spent_paise, after.payments) == (None, 0)
    assert day_of(cal, date(2026, 11, 10)).spent_paise == 0
    assert len(cal.days) == 30


def test_not_spending_left_out(txn):
    rows = [
        txn(date(2026, 11, 2), 1000, "self_transfer"),
        txn(date(2026, 11, 2), 2000, "investment"),
        txn(date(2026, 11, 2), 3000, "card_payment"),
        txn(date(2026, 11, 2), 500, "food", direction="credit"),
    ]
    assert build(rows, count_cards=False).days[1].spent_paise == 0
    assert build(rows, count_cards=True).days[1].spent_paise == 300_000


def test_events_on_their_days(txn):
    salary = txn(date(2026, 11, 1), 85000, "salary", narration="NEFT/CR/1/ACME", direction="credit")
    cal = build(
        [salary],
        bills=[bill(date(2026, 11, 18)), bill(date(2026, 11, 20), "paid_seen")],
        recurring=[
            regular("Netflix", date(2026, 11, 20)),
            regular("Old gym", date(2026, 11, 22), active=False),
        ],
        salary_date=date(2026, 12, 1),
    )
    (credit,) = day_of(cal, date(2026, 11, 1)).events
    assert (credit.kind, credit.expected, credit.amount_paise) == ("salary", False, 8_500_000)
    (due,) = day_of(cal, date(2026, 11, 18)).events
    assert (due.kind, due.label, due.amount_paise, due.expected) == (
        "card_bill",
        "HDFC ••1234",
        1_234_500,
        True,
    )
    (repeat,) = day_of(cal, date(2026, 11, 20)).events
    assert (repeat.kind, repeat.label, repeat.amount_paise) == ("regular", "Netflix", 49_900)
    assert sum(len(d.events) for d in cal.days) == 3


def test_expected_salary_and_regular_before_data_end(txn):
    cal = build(
        [],
        recurring=[
            regular("Rent", date(2026, 11, 5)),
            regular("Pay", date(2026, 11, 28), category="salary"),
        ],
        salary_date=date(2026, 11, 28),
    )
    assert day_of(cal, date(2026, 11, 5)).events == ()  # already covered by the data
    (expected,) = day_of(cal, date(2026, 11, 28)).events
    assert (expected.kind, expected.expected, expected.amount_paise) == ("salary", True, None)


def test_month_total_and_complete(txn):
    rows = [txn(date(2026, 11, 3), 300, "food"), txn(date(2026, 11, 9), 120, "food")]
    cal = build(rows)
    assert cal.spent_paise == 42_000 == sum(d.spent_paise or 0 for d in cal.days)
    assert cal.complete is False
    assert build(rows, data_to=date(2026, 11, 30)).complete is True
