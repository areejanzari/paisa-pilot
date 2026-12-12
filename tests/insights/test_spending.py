from datetime import date

import pytest

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.coverage import check_coverage
from paisa_pilot.insights.data import Period
from paisa_pilot.insights.spending import (
    counts_as_spending,
    month_window,
    pace,
    spending_month,
    usual_levels,
)
from paisa_pilot.storage.preferences import UserSettings

FOOD_NUDGE = UserSettings(nudge_categories=[Category.FOOD])


def history(txn, account="a"):
    """Food ₹900 in Sep, ₹600 in Oct, ₹300 in Nov (usual ₹600); rent ₹1,000 each month."""
    rows = []
    for month, food in [(9, 900), (10, 600), (11, 300)]:
        rows.append(txn(date(2026, month, 5), food, "food", account=account))
        rows.append(txn(date(2026, month, 6), 1000, "rent", account=account))
    return rows


def covered(to: date, start: date = date(2026, 9, 1), account="a", today=None):
    return check_coverage([Period(account, start, to)], today or to, 10)


def line(month, category):
    return next(item for item in month.lines if item.category == category)


def test_spending_rule(txn):
    day = date(2026, 12, 1)
    assert counts_as_spending(txn(day, 1, "food"), True)
    assert counts_as_spending(txn(day, 1, None), True)
    assert not counts_as_spending(txn(day, 1, "self_transfer"), True)
    assert not counts_as_spending(txn(day, 1, "investment"), True)
    assert not counts_as_spending(txn(day, 1, "salary", direction="credit"), True)
    assert not counts_as_spending(txn(day, 1, "food", direction="credit"), True)
    assert counts_as_spending(txn(day, 1, "card_payment"), True)
    assert not counts_as_spending(txn(day, 1, "card_payment"), False)


def test_pace_rounds_half_up():
    assert pace(300_00, date(2026, 12, 10)) == 930_00  # 300 / 10 days x 31
    assert pace(100, date(2026, 11, 3)) == 1000  # 100 / 3 x 30
    assert pace(5_00, date(2026, 12, 1)) == 155_00  # day 1 works
    assert pace(1, date(2026, 12, 2)) == 16  # 15.5 rounds up


def test_usual_is_median_with_zero_months(txn):
    rows = history(txn) + [txn(date(2026, 10, 9), 450, "health")]
    months = [date(2026, 11, 1), date(2026, 10, 1), date(2026, 9, 1)]
    assert usual_levels(rows, months, True) == {"food": 600_00, "rent": 1000_00, "health": 0}


def test_usual_leaves_out_card_bills_and_non_spending(txn):
    rows = [
        txn(date(2026, 11, 2), 5000, "card_payment"),
        txn(date(2026, 11, 2), 5000, "investment"),
        txn(date(2026, 11, 2), 90000, "salary", direction="credit"),
    ]
    assert usual_levels(rows, [date(2026, 11, 1)], True) == {}


def test_window_current_month_from_liquid_accounts(txn):
    rows = [txn(date(2026, 11, 20), 1, "food", account="a")]
    rows.append(txn(date(2026, 12, 5), 1, "food", account="b"))
    w = month_window(rows, liquid=["a"])
    assert (w.month, w.data_to, w.accounts, w.behind) == (
        date(2026, 11, 1),
        date(2026, 11, 20),
        ("a", "b"),
        (),
    )
    w = month_window(rows, liquid=[])
    assert (w.month, w.data_to, w.accounts, w.behind) == (
        date(2026, 12, 1),
        date(2026, 12, 5),
        ("b",),
        ("a",),
    )


def test_window_liquid_account_without_rows_falls_back_to_all(txn):
    rows = [txn(date(2026, 12, 5), 1, "food", account="b")]
    assert month_window(rows, liquid=["missing"]).month == date(2026, 12, 1)


def test_window_behind_account_left_out(txn):
    rows = [
        txn(date(2026, 12, 8), 100, "food", account="a"),
        txn(date(2026, 11, 28), 100, "food", account="b"),
    ]
    w = month_window(rows, liquid=[])
    assert (w.month, w.data_to, w.accounts, w.behind) == (
        date(2026, 12, 1),
        date(2026, 12, 8),
        ("a",),
        ("b",),
    )


def test_window_for_a_given_past_month(txn):
    rows = [txn(date(2026, 12, 8), 1, "food"), txn(date(2026, 11, 3), 1, "food")]
    w = month_window(rows, liquid=[], month=date(2026, 11, 1))
    assert (w.month, w.data_to, w.complete) == (date(2026, 11, 1), date(2026, 11, 30), True)
    assert month_window(rows, liquid=[], month=date(2027, 1, 1)) is None


def test_no_rows_gives_nothing():
    assert month_window([], liquid=[]) is None
    assert spending_month([], [], UserSettings(), {}, date(2026, 12, 1)) is None


def test_month_stops_at_the_earliest_account(txn):
    rows = [
        txn(date(2026, 12, 3), 100, "food", account="a"),
        txn(date(2026, 12, 7), 500, "food", account="a"),
        txn(date(2026, 12, 5), 50, "food", account="b"),
    ]
    month = spending_month(rows, [], UserSettings(), {}, date(2026, 12, 7))
    assert month.data_to == date(2026, 12, 5)
    assert month.spent_paise == 150_00


def test_pace_usual_and_above_usual(txn):
    rows = history(txn) + [txn(date(2026, 12, 11), 300, "food")]
    month = spending_month(
        rows, covered(date(2026, 12, 11)), UserSettings(), {}, date(2026, 12, 11)
    )
    food = line(month, "food")
    assert (month.month, month.data_to, month.complete, month.has_usual) == (
        date(2026, 12, 1),
        date(2026, 12, 11),
        False,
        True,
    )
    assert (food.spent_paise, food.pace_paise, food.usual_paise) == (300_00, 845_45, 600_00)
    assert food.above_usual is True and food.over_budget is None and food.budget_paise is None


def test_complete_month_has_no_pace_and_no_nudge(txn):
    rows = history(txn) + [txn(date(2026, 12, 31), 3000, "food")]
    month = spending_month(rows, covered(date(2026, 12, 31)), FOOD_NUDGE, {}, date(2026, 12, 31))
    food = line(month, "food")
    assert month.complete and food.pace_paise is None
    assert food.above_usual is True and not food.nudge_ready


def test_no_usual_without_three_covered_months(txn):
    rows = history(txn) + [txn(date(2026, 12, 15), 3000, "food")]
    coverage = covered(date(2026, 12, 15), start=date(2026, 10, 1))
    month = spending_month(rows, coverage, FOOD_NUDGE, {}, date(2026, 12, 15))
    food = line(month, "food")
    assert not month.has_usual
    assert (food.usual_paise, food.above_usual, food.nudge_ready) == (None, None, False)


def test_no_usual_when_a_gap_sits_inside(txn):
    rows = history(txn) + [txn(date(2026, 12, 15), 3000, "food")]
    periods = [
        Period("a", date(2026, 9, 1), date(2026, 10, 10)),
        Period("a", date(2026, 10, 20), date(2026, 12, 15)),
    ]
    coverage = check_coverage(periods, date(2026, 12, 15), 10)
    month = spending_month(rows, coverage, FOOD_NUDGE, {}, date(2026, 12, 15))
    assert not month.has_usual


def test_gaps_in_the_month_are_reported(txn):
    rows = [txn(date(2026, 12, 15), 30, "food")]
    periods = [
        Period("a", date(2026, 12, 1), date(2026, 12, 4)),
        Period("a", date(2026, 12, 8), date(2026, 12, 15)),
    ]
    coverage = check_coverage(periods, date(2026, 12, 15), 10)
    month = spending_month(rows, coverage, UserSettings(), {}, date(2026, 12, 15))
    assert [(g.start, g.end) for g in month.gaps] == [(date(2026, 12, 5), date(2026, 12, 7))]


@pytest.mark.parametrize("count_card_payments, spent", [(True, 5_100_00), (False, 100_00)])
def test_card_bills_paid_outside_lines(txn, count_card_payments, spent):
    rows = [txn(date(2026, 12, 4), 100, "food"), txn(date(2026, 12, 5), 5000, "card_payment")]
    settings = UserSettings(count_card_payments=count_card_payments)
    budgets = {Category.CARD_PAYMENT: 100_00}
    month = spending_month(rows, [], settings, budgets, date(2026, 12, 5))
    assert month.card_bills_paid_paise == 5000_00
    assert month.spent_paise == spent
    assert [item.category for item in month.lines] == ["food"]


def test_transfers_and_investments_are_not_lines(txn):
    rows = [
        txn(date(2026, 12, 4), 100, None),
        txn(date(2026, 12, 4), 900, "self_transfer"),
        txn(date(2026, 12, 4), 900, "investment"),
    ]
    month = spending_month(rows, [], UserSettings(), {}, date(2026, 12, 4))
    assert [item.category for item in month.lines] == ["uncategorised"]
    assert month.spent_paise == 100_00


def test_budget_line_without_spending(txn):
    rows = [txn(date(2026, 12, 4), 100, "food")]
    month = spending_month(rows, [], UserSettings(), {Category.HEALTH: 2000_00}, date(2026, 12, 4))
    health = line(month, "health")
    assert (health.spent_paise, health.budget_paise, health.budget_left_paise) == (
        0,
        2000_00,
        2000_00,
    )
    assert health.over_budget is False
    assert [item.category for item in month.lines] == ["food", "health"]


def test_budget_left_can_go_negative(txn):
    rows = [txn(date(2026, 12, 20), 3000, "food")]
    month = spending_month(rows, [], UserSettings(), {Category.FOOD: 2000_00}, date(2026, 12, 20))
    food = line(month, "food")
    assert food.budget_left_paise == -1000_00 and food.over_budget is True


@pytest.mark.parametrize(
    "day, settings, today, ready",
    [
        (11, FOOD_NUDGE, date(2026, 12, 11), True),
        (10, FOOD_NUDGE, date(2026, 12, 10), False),  # not after day 10
        (11, FOOD_NUDGE, date(2026, 12, 22), False),  # data 11 days old: stale
        (11, FOOD_NUDGE, date(2026, 12, 21), True),  # 10 days old: still fresh
        (11, UserSettings(), date(2026, 12, 11), False),  # food not a nudge category
        (
            11,
            UserSettings(nudge_categories=[Category.FOOD], nudge_threshold_pct=50),
            date(2026, 12, 11),
            False,
        ),
    ],
)
def test_nudge_rules(txn, day, settings, today, ready):
    # Food ₹300 by day 10 or 11: pace ₹930 or ₹845, usual ₹600 (+25% = ₹750, +50% = ₹900).
    rows = history(txn) + [txn(date(2026, 12, day), 300, "food")]
    month = spending_month(rows, covered(date(2026, 12, day)), settings, {}, today)
    assert line(month, "food").nudge_ready is ready


def test_nudge_uses_budget_before_usual(txn):
    rows = history(txn) + [txn(date(2026, 12, 11), 300, "food")]
    coverage = covered(date(2026, 12, 11))
    today = date(2026, 12, 11)
    generous = spending_month(rows, coverage, FOOD_NUDGE, {Category.FOOD: 2000_00}, today)
    assert not line(generous, "food").nudge_ready  # pace ₹845 is under a ₹2,000 budget
    tight = spending_month(rows, coverage, FOOD_NUDGE, {Category.FOOD: 500_00}, today)
    assert line(tight, "food").nudge_ready


def test_priya_food_is_nudge_ready(priya):
    end = date(2026, 12, 20)
    txns, periods, settings, budgets = priya(end)
    month = spending_month(txns, check_coverage(periods, end, 10), settings, budgets, end)
    food = line(month, "food")
    assert month.has_usual and month.fresh and month.behind == ()
    assert food.nudge_ready and food.over_budget
    assert [item.category for item in month.lines if item.nudge_ready] == ["food"]


def test_statement_end_counts_as_data_even_without_transactions(txn):
    rows = [txn(date(2026, 12, d), 10, "food", account="a") for d in range(1, 21)]
    rows.append(txn(date(2026, 12, 2), 10, "food", account="b"))
    rows.append(txn(date(2026, 11, 28), 10, "food", account="c"))
    coverage = check_coverage(
        [Period(a, date(2026, 12, 1), date(2026, 12, 20)) for a in "abc"], date(2026, 12, 20), 10
    )
    month = spending_month(rows, coverage, UserSettings(), {}, date(2026, 12, 20))
    assert (month.data_to, month.accounts, month.behind) == (
        date(2026, 12, 20),
        ("a", "b", "c"),
        (),
    )
    assert month.fresh


def test_a_new_account_does_not_switch_off_usual_levels(txn):
    rows = history(txn) + [txn(date(2026, 12, 11), 300, "food")]
    rows.append(txn(date(2026, 12, 3), 50, "food", account="new"))
    coverage = check_coverage(
        [
            Period("a", date(2026, 9, 1), date(2026, 12, 11)),
            Period("new", date(2026, 12, 1), date(2026, 12, 11)),
        ],
        date(2026, 12, 11),
        10,
    )
    month = spending_month(rows, coverage, FOOD_NUDGE, {}, date(2026, 12, 11))
    assert month.has_usual and line(month, "food").usual_paise == 600_00
