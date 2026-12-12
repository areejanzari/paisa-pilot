from datetime import date, timedelta

from paisa_pilot.insights.recurring import PriceRise, find_recurring, subscriptions

AS_OF = {"a": date(2026, 6, 20)}


def monthly(txn, name, amounts, start_month=1, category="entertainment", day=15):
    return [
        txn(date(2026, start_month + i, day), amount, category, narration=f"UPI/DR/{i}/{name}")
        for i, amount in enumerate(amounts)
    ]


def test_monthly_subscription_found(txn):
    [item] = find_recurring(monthly(txn, "STREAMY", [199] * 5), {"a": date(2026, 5, 20)})
    assert (item.name, item.cadence, item.charges) == ("STREAMY", "monthly", 5)
    assert (item.first_date, item.last_date) == (date(2026, 1, 15), date(2026, 5, 15))
    assert (item.median_paise, item.latest_paise, item.monthly_paise) == (199_00, 199_00, 199_00)
    assert (item.usual_day, item.next_date, item.active) == (15, date(2026, 6, 15), True)
    assert item.price_rise is None and item.category == "entertainment"


def test_weekly_subscription_monthly_cost(txn):
    rows = [
        txn(date(2026, 6, 1) + timedelta(days=7 * i), 100, "food", narration="UPI/DR/1/MILKMAN")
        for i in range(4)
    ]
    [item] = find_recurring(rows, AS_OF)
    assert (item.cadence, item.monthly_paise, item.usual_day) == ("weekly", 433_33, 1)


def test_two_charges_are_not_recurring(txn):
    assert find_recurring(monthly(txn, "STREAMY", [199, 199]), AS_OF) == []


def test_amounts_outside_ten_percent_break_it(txn):
    assert find_recurring(monthly(txn, "STREAMY", [100, 100, 112]), AS_OF) == []
    assert len(find_recurring(monthly(txn, "STREAMY", [100, 100, 110]), AS_OF)) == 1


def test_credits_and_other_accounts_are_separate(txn):
    rows = monthly(txn, "STREAMY", [199] * 2)
    rows.append(
        txn(date(2026, 3, 15), 199, "entertainment", narration="UPI/DR/9/STREAMY", account="b")
    )
    rows += [
        txn(date(2026, m, 1), 500, "refund", narration="UPI/CR/1/STREAMY", direction="credit")
        for m in (1, 2, 3)
    ]
    assert find_recurring(rows, AS_OF) == []


def test_two_skipped_months_break_the_run(txn):
    rows = [r for r in monthly(txn, "STREAMY", [199] * 8) if r.txn_date.month not in (4, 5)]
    [item] = find_recurring(rows, {"a": date(2026, 8, 20)})
    assert (item.charges, item.first_date) == (3, date(2026, 6, 15))


def test_price_rise_seen_after_a_second_charge(txn):
    rows = monthly(txn, "NETFLIX", [649] * 6 + [699] * 2)
    [item] = find_recurring(rows, {"a": date(2026, 8, 15)})
    assert item.price_rise == PriceRise(649_00, 699_00, date(2026, 7, 15))
    assert item.latest_paise == item.monthly_paise == 699_00


def test_old_price_rise_not_flagged(txn):
    rows = monthly(txn, "NETFLIX", [649] * 4 + [699] * 5)
    [item] = find_recurring(rows, {"a": date(2026, 9, 15)})
    assert item.price_rise is None


def test_small_change_is_not_a_rise(txn):
    rows = monthly(txn, "NETFLIX", [100] * 4 + [101])
    [item] = find_recurring(rows, {"a": date(2026, 5, 15)})
    assert item.price_rise is None


def test_cancelled_subscription_not_active(txn):
    rows = monthly(txn, "STREAMY", [199] * 3)  # last charge 15 Mar
    [item] = find_recurring(rows, {"a": date(2026, 4, 25)})  # 41 days
    assert not item.active
    [item] = find_recurring(rows, {"a": date(2026, 4, 24)})  # 40 days
    assert item.active


def test_subscriptions_leave_out_rent_emi_and_loans(txn):
    rows = (
        monthly(txn, "STREAMY", [199] * 3)
        + monthly(txn, "LANDLORD", [20000] * 3, category="rent")
        + monthly(txn, "BIG BANK", [8000] * 3, category="emi")
        + monthly(txn, "PHONE CO", [399] * 2 + [429], category="bills")
        + monthly(txn, "MY LENDER", [5000] * 3, category="bills")
    )
    items = find_recurring(rows, {"a": date(2026, 3, 20)})
    lender = next(i.payee_key for i in items if i.name == "MY LENDER")
    subs = subscriptions(items, loan_payees=[lender])
    assert [s.name for s in subs.active] == ["PHONE CO", "STREAMY"]
    assert subs.monthly_total_paise == 429_00 + 199_00
    assert subs.price_rises == 1
    assert len(items) == 5


def test_priya_subscriptions(priya):
    end = date(2026, 12, 20)
    txns, *_ = priya(end)
    items = find_recurring(txns, {"priya-savings": end})
    subs = subscriptions(items, loan_payees=())
    assert sorted(s.name for s in subs.active) == [
        "ACT FIBERNET",
        "AIRTEL POSTPAID",
        "APPLE ICLOUD",
        "JIOHOTSTAR",
        "NETFLIX",
        "SPOTIFY",
        "YOUTUBE PREMIUM",
    ]
    netflix = next(s for s in subs.active if s.name == "NETFLIX")
    assert subs.price_rises == 1 and netflix.price_rise.latest_paise == 699_00
    assert "BAJAJ FINANCE" in [r.name for r in items if r.category == "emi"]


def dated(txn, name, days, amount=199, category="entertainment"):
    return [
        txn(day, amount, category, narration=f"UPI/DR/{i}/{name}") for i, day in enumerate(days)
    ]


def test_price_rise_above_ten_percent_is_flagged(txn):
    rows = monthly(txn, "NETFLIX", [499] * 10 + [649] * 2)
    [item] = find_recurring(rows, {"a": date(2026, 12, 15)})
    assert item.price_rise == PriceRise(499_00, 649_00, date(2026, 11, 15))
    assert (item.charges, item.median_paise, item.monthly_paise) == (12, 649_00, 649_00)


def test_a_bill_that_changes_every_month_is_not_recurring(txn):
    rows = monthly(txn, "POWER CO", [1100, 2400, 1500, 1600, 2200], category="bills")
    assert find_recurring(rows, {"a": date(2026, 5, 20)}) == []


def test_weekend_shift_keeps_it(txn):
    days = [date(2026, 1, 5), date(2026, 2, 6), date(2026, 3, 5), date(2026, 4, 6)]
    [item] = find_recurring(dated(txn, "BIG BANK", days), {"a": date(2026, 4, 10)})
    assert (item.cadence, item.charges) == ("monthly", 4)


def test_late_payment_keeps_it(txn):
    days = [date(2026, 1, 22), date(2026, 2, 22), date(2026, 3, 31), date(2026, 4, 24)]
    [item] = find_recurring(dated(txn, "AIRTEL", days), {"a": date(2026, 4, 30)})
    assert item.charges == 4


def test_missing_month_is_bridged(txn):
    days = [date(2026, m, 15) for m in range(1, 11)] + [date(2026, 12, 15)]
    [item] = find_recurring(dated(txn, "STREAMY", days), {"a": date(2026, 12, 20)})
    assert (item.charges, item.first_date) == (11, date(2026, 1, 15))


def test_a_repeat_on_the_same_day_is_ignored(txn):
    days = [date(2026, m, 15) for m in range(1, 6)] + [date(2026, 5, 15)]
    [item] = find_recurring(dated(txn, "STREAMY", days), {"a": date(2026, 5, 20)})
    assert (item.cadence, item.charges) == ("monthly", 5)
