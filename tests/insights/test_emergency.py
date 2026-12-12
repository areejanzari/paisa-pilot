from datetime import date
from decimal import Decimal

from paisa_pilot.insights.coverage import check_coverage
from paisa_pilot.insights.data import Period
from paisa_pilot.insights.emergency import (
    AccountBalance,
    emergency_cover,
    full_months,
    liquid_accounts,
)
from paisa_pilot.storage.preferences import UserSettings

DEC = date(2026, 12, 1)
TODAY = date(2026, 12, 8)


def coverage(*periods, today=TODAY):
    return check_coverage([Period(*p) for p in periods], today, 10)


FULL = coverage(("a", date(2026, 8, 1), date(2026, 12, 8)))


def balance(rupees, account="a", as_of=TODAY):
    return {account: AccountBalance(account, as_of, round(rupees * 100))}


def three_months(txn, sep=20000, octo=30000, nov=40000):
    return [
        txn(date(2026, 9, 5), sep, "rent"),
        txn(date(2026, 10, 5), octo, "rent"),
        txn(date(2026, 11, 5), nov, "rent"),
    ]


def cover(txns, balances=None, cov=FULL, settings=None, no_balance=(), today=TODAY):
    return emergency_cover(
        balance(120000) if balances is None else balances,
        list(no_balance),
        txns,
        cov,
        settings or UserSettings(),
        DEC,
        today,
    )


def test_cover_from_three_full_months(txn):
    c = cover(three_months(txn))
    assert c.months_used == (date(2026, 11, 1), date(2026, 10, 1), date(2026, 9, 1))
    assert c.liquid_paise == 120_000_00
    assert c.essential_monthly_paise == 30_000_00
    assert c.cover_months == Decimal("4.0")
    assert (c.target_months, c.below_target) == (6, True)
    assert (c.as_of, c.stale) == (TODAY, False)


def test_only_essential_categories_count(txn):
    rows = three_months(txn) + [txn(date(2026, m, 9), 10000, "food") for m in (9, 10, 11)]
    assert cover(rows).essential_monthly_paise == 30_000_00


def test_current_month_is_left_out(txn):
    rows = three_months(txn) + [txn(date(2026, 12, 5), 99000, "rent")]
    assert cover(rows).essential_monthly_paise == 30_000_00


def test_iou_rows_do_not_count(txn):
    rows = three_months(txn) + [txn(date(2026, 10, 9), 50000, "owed_to_me")]
    assert cover(rows).essential_monthly_paise == 30_000_00


def test_one_full_month_of_data(txn):
    c = cover(three_months(txn), cov=coverage(("a", date(2026, 11, 1), TODAY)))
    assert c.months_used == (date(2026, 11, 1),)
    assert c.essential_monthly_paise == 40_000_00
    assert c.cover_months == Decimal("3.0")


def test_month_with_a_gap_is_left_out(txn):
    cov = coverage(("a", date(2026, 8, 1), date(2026, 10, 10)), ("a", date(2026, 10, 15), TODAY))
    c = cover(three_months(txn), cov=cov)
    assert c.months_used == (date(2026, 11, 1), date(2026, 9, 1))
    assert c.essential_monthly_paise == 30_000_00


def test_rounding_to_a_tenth(txn):
    c = cover(three_months(txn, 10000, 10000, 10000), balances=balance(35500))
    assert c.cover_months == Decimal("3.6")  # 3.55 rounds half up


def test_no_essentials_gives_no_figure(txn):
    c = cover([txn(date(2026, 10, 9), 500, "food")])
    assert (c.essential_monthly_paise, c.cover_months, c.below_target) == (None, None, None)


def test_no_full_months_gives_no_figure(txn):
    c = cover(three_months(txn), cov=coverage(("a", date(2026, 12, 1), TODAY)))
    assert c.months_used == ()
    assert c.cover_months is None


def test_negative_balance_is_zero_cover(txn):
    c = cover(three_months(txn), balances=balance(-5000))
    assert c.cover_months == Decimal("0.0")
    assert c.below_target is True


def test_target_met(txn):
    c = cover(three_months(txn), settings=UserSettings(emergency_target_months=3))
    assert c.below_target is False


def test_liquid_accounts():
    assert liquid_accounts(UserSettings(liquid_accounts=["b"]), {"a", "b"}) == ["b"]
    assert liquid_accounts(UserSettings(liquid_accounts=["gone"]), {"b", "a"}) == ["a", "b"]
    assert liquid_accounts(UserSettings(), {"b", "a"}) == ["a", "b"]


def test_liquid_setting_limits_balances(txn):
    balances = balance(100000) | balance(50000, "b")
    c = cover(three_months(txn), balances=balances, settings=UserSettings(liquid_accounts=["a"]))
    assert c.liquid_paise == 100_000_00
    assert [b.account for b in c.balances] == ["a"]


def test_account_without_balance_is_listed(txn):
    c = cover(three_months(txn), no_balance=["b"])
    assert c.no_balance == ("b",)
    assert c.liquid_paise == 120_000_00


def test_stale_when_oldest_balance_is_old(txn):
    balances = balance(1000, "a", date(2026, 12, 1)) | balance(1000, "b", date(2026, 11, 20))
    c = cover(three_months(txn), balances=balances, today=date(2026, 12, 6))
    assert (c.as_of, c.stale) == (date(2026, 11, 20), True)


def test_full_months_ignores_accounts_opened_later():
    cov = coverage(("a", date(2026, 8, 1), TODAY), ("b", date(2026, 11, 1), TODAY))
    assert full_months(cov, DEC) == (date(2026, 11, 1), date(2026, 10, 1), date(2026, 9, 1))


def test_priya_cover(priya):
    txns, periods, settings, _ = priya(date(2026, 12, 8))
    cov = check_coverage(periods, TODAY, settings.stale_data_days)
    balances = {"priya-savings": AccountBalance("priya-savings", TODAY, 50_000_00)}
    c = emergency_cover(balances, [], txns, cov, settings, DEC, TODAY)
    assert len(c.months_used) == 3
    assert c.cover_months is not None and c.cover_months > 0


def test_no_balance_anywhere_gives_no_figure(txn):
    c = cover(three_months(txn), balances={}, no_balance=["a"])
    assert (c.cover_months, c.below_target, c.as_of, c.stale) == (None, None, None, False)
    assert c.no_balance == ("a",)
    assert c.essential_monthly_paise == 30_000_00


def test_closed_account_does_not_switch_cover_off():
    cov = coverage(("a", date(2026, 8, 1), TODAY), ("old", date(2026, 1, 1), date(2026, 5, 31)))
    assert full_months(cov, DEC) == (date(2026, 11, 1), date(2026, 10, 1), date(2026, 9, 1))
