from datetime import date

import pytest

from paisa_pilot.insights.emergency import AccountBalance
from paisa_pilot.insights.forecast import (
    CardBillDue,
    expected_debits,
    forecast,
    next_salary_date,
    salary_day_from_history,
)
from paisa_pilot.insights.recurring import Recurring, find_recurring
from paisa_pilot.storage.preferences import UserSettings

AS_OF = date(2026, 12, 8)
SALARY = date(2027, 1, 1)


def item(
    name,
    next_date,
    rupees,
    *,
    cadence="monthly",
    category="bills",
    account="a",
    active=True,
    usual_day=None,
):
    paise = round(rupees * 100)
    return Recurring(
        payee_key=f"debit:{name}",
        name=name,
        account=account,
        category=category,
        cadence=cadence,
        charges=3,
        first_date=date(2026, 9, 1),
        last_date=date(2026, 11, 1),
        median_paise=paise,
        latest_paise=paise,
        monthly_paise=paise,
        usual_day=next_date.day if usual_day is None else usual_day,
        next_date=next_date,
        active=active,
        price_rise=None,
    )


def salary(txn, day):
    return txn(day, 85000, "salary", narration="NEFT/CR/1/ACME SALARY", direction="credit")


def balances(*pairs):
    return {a: AccountBalance(a, d, round(r * 100)) for a, d, r in pairs}


def test_salary_day_from_history(txn):
    rows = [
        salary(txn, date(2026, 9, 1)),
        salary(txn, date(2026, 10, 1)),
        salary(txn, date(2026, 11, 2)),
    ]
    assert salary_day_from_history(rows) == 1
    assert (
        salary_day_from_history([salary(txn, date(2026, 9, 2)), salary(txn, date(2026, 10, 1))])
        == 1
    )  # lower median
    assert salary_day_from_history([txn(date(2026, 9, 1), 100, "food")]) is None


@pytest.mark.parametrize(
    "day, after, expected",
    [
        (1, date(2026, 12, 8), date(2027, 1, 1)),
        (25, date(2026, 12, 8), date(2026, 12, 25)),
        (8, date(2026, 12, 8), date(2027, 1, 8)),  # as-of on the salary day → next month
        (31, date(2027, 2, 3), date(2027, 2, 28)),
        (31, date(2026, 11, 3), date(2026, 11, 30)),
        (30, date(2027, 2, 28), date(2027, 3, 30)),
    ],
)
def test_next_salary_date(day, after, expected):
    assert next_salary_date(day, after) == expected


def test_monthly_and_weekly_occurrences():
    items = [
        item("GYM", date(2026, 12, 10), 500, cadence="weekly", usual_day=4),
        item("RENT", date(2026, 12, 5), 22000, category="rent"),  # overdue
        item("BROADBAND", date(2026, 11, 20), 799, usual_day=20),  # two dates, both before salary
    ]
    got = expected_debits(items, {"a"}, {"a": AS_OF}, date(2027, 1, 1))
    assert [(e.name, e.due_date, e.overdue) for e in got] == [
        ("BROADBAND", date(2026, 11, 20), True),
        ("RENT", date(2026, 12, 5), True),
        ("GYM", date(2026, 12, 10), False),
        ("GYM", date(2026, 12, 17), False),
        ("BROADBAND", date(2026, 12, 20), False),
        ("GYM", date(2026, 12, 24), False),
        ("GYM", date(2026, 12, 31), False),
    ]


def test_payment_due_on_salary_day_is_left_out():
    got = expected_debits([item("RENT", SALARY, 100)], {"a"}, {"a": AS_OF}, SALARY)
    assert got == []


def test_card_payment_inactive_and_other_accounts_left_out():
    items = [
        item("HDFC CARD", date(2026, 12, 29), 13000, category="card_payment"),
        item("OLD", date(2026, 12, 12), 100, active=False),
        item("ELSEWHERE", date(2026, 12, 12), 100, account="b"),
    ]
    assert expected_debits(items, {"a"}, {"a": AS_OF, "b": AS_OF}, SALARY) == []


def test_forecast_components_add_up(txn):
    items = [item("RENT", date(2026, 12, 10), 20000), item("SPOTIFY", date(2026, 12, 12), 119)]
    bills = [
        CardBillDue("hdfc", date(2026, 12, 20), 15_000_00, False),
        CardBillDue("icici", date(2026, 12, 22), 5_000_00, True),  # paid
        CardBillDue("axis", date(2027, 1, 5), 7_000_00, False),  # due after salary
    ]
    f = forecast(
        balances(("a", AS_OF, 50000)),
        [],
        [salary(txn, date(2026, 12, 1))],
        items,
        UserSettings(),
        AS_OF,
        bills,
        card_bills_tracked=True,
    )
    assert (f.salary_date, f.salary_day_source) == (SALARY, "history")
    assert f.expected_paise == 20_119_00
    assert [b.card for b in f.card_bills] == ["hdfc"]
    assert f.card_bills_paise == 15_000_00
    assert f.forecast_paise == 50_000_00 - 20_119_00 - 15_000_00
    assert (f.as_of, f.stale, f.days_old, f.card_bills_tracked) == (AS_OF, False, 0, True)


def test_settings_salary_day_wins(txn):
    f = forecast(
        balances(("a", AS_OF, 1000)),
        [],
        [salary(txn, date(2026, 12, 1))],
        [],
        UserSettings(salary_day=25),
        AS_OF,
    )
    assert (f.salary_date, f.salary_day_source) == (date(2026, 12, 25), "settings")


def test_unknown_salary_day_gives_no_forecast():
    f = forecast(
        balances(("a", AS_OF, 1000)),
        [],
        [],
        [item("RENT", date(2026, 12, 10), 100)],
        UserSettings(),
        AS_OF,
    )
    assert (f.salary_date, f.salary_day_source, f.forecast_paise) == (None, None, None)
    assert f.balance_paise == 1_000_00
    assert f.expected == ()


def test_two_accounts_oldest_as_of_and_stale(txn):
    f = forecast(
        balances(("a", AS_OF, 1000), ("b", date(2026, 12, 1), 2000)),
        ["c"],
        [salary(txn, date(2026, 12, 1))],
        [item("RENT", date(2026, 12, 5), 100, account="b")],
        UserSettings(),
        date(2026, 12, 15),
    )
    assert (f.as_of, f.stale, f.days_old) == (date(2026, 12, 1), True, 14)
    assert f.balance_paise == 3_000_00
    assert f.no_balance == ("c",)
    [rent] = f.expected
    assert rent.overdue is False  # account b's data ends 1 Dec, before the 5th
    assert f.salary_date == date(2027, 1, 1)


def test_liquid_setting_limits_forecast(txn):
    f = forecast(
        balances(("a", AS_OF, 1000), ("b", AS_OF, 2000)),
        [],
        [salary(txn, date(2026, 12, 1))],
        [item("RENT", date(2026, 12, 10), 100, account="b")],
        UserSettings(liquid_accounts=["a"]),
        AS_OF,
    )
    assert (f.balance_paise, f.expected) == (1_000_00, ())


def test_priya_forecast(priya):
    txns, _, settings, _ = priya(AS_OF)
    items = find_recurring(txns, {"priya-savings": AS_OF})
    f = forecast(balances(("priya-savings", AS_OF, 50000)), [], txns, items, settings, AS_OF)
    assert (f.salary_date, f.salary_day_source) == (SALARY, "history")
    assert [e.name for e in f.expected] == [
        "BAJAJ FINANCE",
        "SPOTIFY",
        "ATM WDL MG ROAD",
        "YOUTUBE PREMIUM",
        "JIOHOTSTAR",
        "AIRTEL POSTPAID",
        "APPLE ICLOUD",
    ]
    assert f.expected_paise == 11_471_00
    assert f.card_bills_tracked is False


def test_no_balance_anywhere_gives_no_forecast(txn):
    f = forecast(
        {},
        ["a"],
        [salary(txn, date(2026, 12, 1))],
        [item("RENT", date(2026, 12, 10), 1)],
        UserSettings(),
        AS_OF,
    )
    assert (f.forecast_paise, f.salary_date, f.as_of, f.days_old, f.stale) == (
        None,
        None,
        None,
        None,
        False,
    )
    assert f.no_balance == ("a",)
    assert f.expected == ()


def test_salary_already_in_a_newer_balance_is_not_counted_again(txn):
    f = forecast(
        balances(("savings", date(2026, 12, 25), 10000), ("salary", date(2027, 1, 3), 120000)),
        [],
        [salary(txn, date(2026, 12, 1))],
        [],
        UserSettings(salary_day=1),
        date(2027, 1, 4),
    )
    assert f.salary_date == date(2027, 2, 1)  # 1 Jan's salary is already in the newer balance
    assert f.as_of == date(2026, 12, 25)  # the stale check still uses the oldest date
