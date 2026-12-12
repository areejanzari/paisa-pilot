from datetime import date
from decimal import Decimal

import pytest

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.coverage import check_coverage
from paisa_pilot.insights.data import Period
from paisa_pilot.insights.summary import monthly_summary
from paisa_pilot.storage.preferences import UserSettings

NOV = date(2026, 11, 1)
DAY = date(2026, 11, 10)


def summary(rows, settings=None, budgets=None, coverage=()):
    return monthly_summary(rows, NOV, list(coverage), settings or UserSettings(), budgets or {})


def mixed(txn):
    return [
        txn(DAY, 1000, "rent"),
        txn(DAY, 300, "food"),
        txn(DAY, 200, None),
        txn(DAY, 5000, "self_transfer"),
        txn(DAY, 2000, "investment"),
        txn(DAY, 4000, "card_payment", narration="BILLDESK/1/HDFC CARD"),
        txn(DAY, 90000, "salary", direction="credit"),
        txn(date(2026, 11, 30), 1, "food"),
    ]


def test_no_rows_in_the_month_gives_nothing(txn):
    assert summary([]) is None
    assert summary([txn(date(2026, 12, 1), 1, "food")]) is None


def test_lines_sum_exactly_to_debits(txn):
    s = summary(mixed(txn))
    assert s.debits_paise == 12_501_00
    assert sum(item.total_paise for item in s.lines) == s.debits_paise
    assert [(item.category, item.counted) for item in s.lines] == [
        ("self_transfer", False),
        ("card_payment", True),
        ("investment", False),
        ("rent", True),
        ("food", True),
        ("uncategorised", True),
    ]
    assert next(i for i in s.lines if i.category == "food").transactions == 2


def test_uncategorised_rows_are_spending_and_wants(txn):
    s = summary([txn(DAY, 200, None)])
    assert s.spending_paise == s.wants_paise == 200_00


@pytest.mark.parametrize("count_cards", [True, False])
def test_needs_wants_and_card_bills_add_up_to_spending(txn, count_cards):
    s = summary(mixed(txn), UserSettings(count_card_payments=count_cards))
    assert (s.needs_paise, s.wants_paise, s.card_bills_paid_paise) == (1000_00, 501_00, 4000_00)
    cards = s.card_bills_paid_paise if count_cards else 0
    assert s.needs_paise + s.wants_paise + cards == s.spending_paise
    assert next(i for i in s.lines if i.category == "card_payment").counted is count_cards


def test_income_ignores_transfers_refunds_and_repayments(txn):
    rows = [
        txn(DAY, 1000, "salary", direction="credit"),
        txn(DAY, 50, "refund", direction="credit"),
        txn(DAY, 200, "person_transfer", direction="credit"),
        txn(DAY, 70, "self_transfer", direction="credit"),
        txn(DAY, 80, "investment", direction="credit"),
        txn(DAY, 300, None, direction="credit"),
        txn(DAY, 400, "food"),
    ]
    s = summary(rows)
    assert s.income_paise == 1300_00
    assert s.savings_rate_pct == Decimal("69.2")  # (1300 - 400) / 1300


def test_savings_rate_none_without_income_and_can_be_negative(txn):
    assert summary([txn(DAY, 400, "food")]).savings_rate_pct is None
    rows = [txn(DAY, 100, "salary", direction="credit"), txn(DAY, 150, "food")]
    assert summary(rows).savings_rate_pct == Decimal("-50.0")


def test_savings_rate_rounds_half_up(txn):
    rows = [txn(DAY, 400, "salary", direction="credit"), txn(DAY, 351, "food")]
    assert summary(rows).savings_rate_pct == Decimal("12.3")  # exactly 12.25


def test_biggest_five_and_top_merchants(txn):
    rows = [
        txn(DAY, amount, "shopping", narration=f"UPI/DR/{i}/SHOP{chr(65 + i)}")
        for i, amount in enumerate([10, 70, 30, 70, 50, 60, 20, 40, 80, 90, 15, 25])
    ]
    rows.append(txn(DAY, 999, "self_transfer", narration="UPI/DR/1/ME"))
    rows += [txn(DAY, 5, "food", narration="UPI/DR/9/SHOPA") for _ in range(3)]
    s = summary(rows)
    assert [b.amount_paise for b in s.biggest] == [90_00, 80_00, 70_00, 70_00, 60_00]
    assert [b.merchant for b in s.biggest[2:4]] == ["SHOPB", "SHOPD"]  # tie: earlier id first
    assert s.biggest[0].category == "shopping" and s.biggest[0].txn_date == DAY
    assert len(s.merchants) == 10
    assert s.merchants[0].merchant == "SHOPJ" and s.merchants[0].total_paise == 90_00
    assert "ME" not in [m.merchant for m in s.merchants]
    shop_a = [m for m in s.merchants if m.merchant == "SHOPA"]
    assert shop_a[0].transactions == 4 and shop_a[0].total_paise == 25_00  # tie with SHOPL: by name
    assert [m.merchant for m in s.merchants][-2:] == ["SHOPA", "SHOPL"]


def test_small_leaks_flag(txn):
    rows = [txn(DAY, 100, "food") for _ in range(20)] + [txn(DAY, 8000, "rent")]
    s = summary(rows)  # ₹2,000 of ₹10,000 = 20%
    leaks = s.small_leaks
    assert (leaks.limit_paise, leaks.transactions, leaks.total_paise) == (500_00, 20, 2000_00)
    assert (leaks.share_pct, leaks.flagged) == (10, True)
    assert not summary(rows, UserSettings(small_leak_share_pct=25)).small_leaks.flagged
    at_limit = summary([txn(DAY, 500, "food"), txn(DAY, 600, "rent")]).small_leaks
    assert at_limit.transactions == 0  # under the limit, not at it


def test_lines_carry_usual_and_budget(txn):
    rows = [txn(date(2026, m, 5), food, "food") for m, food in [(8, 900), (9, 600), (10, 300)]]
    rows += [txn(DAY, 700, "food"), txn(DAY, 100, "self_transfer")]
    coverage = check_coverage([Period("a", date(2026, 8, 1), date(2026, 11, 30))], DAY, 10)
    s = summary(rows, budgets={Category.FOOD: 650_00}, coverage=coverage)
    food = next(i for i in s.lines if i.category == "food")
    moved = next(i for i in s.lines if i.category == "self_transfer")
    assert (food.usual_paise, food.budget_paise) == (600_00, 650_00)
    assert (moved.usual_paise, moved.budget_paise) == (None, None)
    assert summary(rows).lines[0].usual_paise is None  # no coverage, no usual


def test_gaps_and_completeness(txn):
    rows = [txn(DAY, 1, "food"), txn(date(2026, 11, 20), 1, "food")]
    periods = [
        Period("a", date(2026, 11, 1), date(2026, 11, 4)),
        Period("a", date(2026, 11, 8), date(2026, 11, 20)),
    ]
    s = summary(rows, coverage=check_coverage(periods, DAY, 10))
    assert (s.data_to, s.complete) == (date(2026, 11, 20), False)
    assert [(g.start, g.end) for g in s.gaps] == [(date(2026, 11, 5), date(2026, 11, 7))]


def test_priya_november_summary(priya):
    end = date(2026, 12, 20)
    txns, periods, settings, budgets = priya(end)
    s = monthly_summary(txns, NOV, check_coverage(periods, end, 10), settings, budgets)
    assert s.complete and s.gaps == ()
    assert sum(item.total_paise for item in s.lines) == s.debits_paise
    assert s.income_paise >= 85_000_00 and s.savings_rate_pct is not None
    assert len(s.biggest) == 5
    assert (s.biggest[0].merchant, s.biggest[0].amount_paise) == ("SHARMA RENTALS", 22_000_00)


def test_summary_names_counted_and_left_out_accounts(txn):
    rows = [txn(DAY, 100, "food", account="a"), txn(date(2026, 10, 20), 100, "food", account="b")]
    s = summary(rows)
    assert (s.accounts, s.behind) == (("a",), ("b",))


def test_summary_splits_recurring_and_one_off(txn):
    rows = [
        txn(DAY, 199, "entertainment", narration="UPI/DR/1/STREAMY"),
        txn(DAY, 300, "food", narration="UPI/DR/2/CAFE"),
        txn(DAY, 900, "self_transfer", narration="UPI/DR/3/ME"),
    ]
    pairs = {("a", rows[0].payee_key), ("a", rows[2].payee_key)}
    s = monthly_summary(rows, NOV, [], UserSettings(), {}, recurring=pairs)
    assert (s.recurring_paise, s.one_off_paise, s.spending_paise) == (199_00, 300_00, 499_00)
    plain = summary(rows)
    assert (plain.recurring_paise, plain.one_off_paise) == (0, 499_00)


def test_owed_line_keeps_summary_exact(txn):
    from paisa_pilot.insights.ious import Iou, apply_ious

    split = txn(DAY, 1800, "person_transfer", narration="UPI/DR/1/ANKIT VERMA")
    rows = [split, txn(DAY, 500, "food")]
    s = summary(apply_ious(rows, [Iou(1, split.id, "split", 900_00, "Ankit", None)], []))
    owed = next(item for item in s.lines if item.category == "owed_to_me")
    assert (owed.total_paise, owed.counted) == (900_00, False)
    assert sum(item.total_paise for item in s.lines) == s.debits_paise == 2_300_00
    assert s.spending_paise == 1_400_00


def test_confirmed_repayment_not_in_income(txn):
    from paisa_pilot.insights.ious import Iou, Repayment, apply_ious

    lent = txn(date(2026, 10, 5), 6000, "person_transfer", narration="UPI/DR/1/ANKIT VERMA")
    back = txn(DAY, 2000, None, narration="UPI/CR/2/ANKIT VERMA", direction="credit")
    pay = txn(DAY, 90000, "salary", direction="credit")
    rows = apply_ious(
        [lent, back, pay],
        [Iou(1, lent.id, "lent", 6_000_00, "Ankit", None)],
        [Repayment(1, back.id, 2_000_00)],
    )
    assert summary(rows).income_paise == 90_000_00
