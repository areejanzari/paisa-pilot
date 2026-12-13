from datetime import date, timedelta
from itertools import pairwise
from statistics import median

import pytest

from paisa_pilot.categoriser import Category, payee_key
from paisa_pilot.demo.priya import ACCOUNT, generate
from paisa_pilot.parsers.bank.columns import parse_amount
from paisa_pilot.parsers.bank.layout import parse_date
from paisa_pilot.parsers.bank.models import Direction
from paisa_pilot.storage.preferences import UserSettings

END = date(2026, 12, 20)
DATA = generate(END)
ROWS = [t for s in DATA.statements for t in s.transactions]
CURRENT = DATA.statements[-1]
SUBSCRIPTIONS = [
    "NETFLIX",
    "SPOTIFY",
    "YOUTUBE PREMIUM",
    "JIOHOTSTAR",
    "APPLE ICLOUD",
    "ACT FIBERNET",
    "AIRTEL POSTPAID",
]


def rows_to(name: str, rows=ROWS):
    return [t for t in rows if t.narration.endswith("/" + name)]


def test_same_end_and_seed_give_the_same_data():
    assert generate(END, seed=7) == generate(END, seed=7)


def test_different_seeds_give_different_data():
    assert generate(END, seed=1) != generate(END, seed=2)


@pytest.mark.parametrize(
    "end", [date(2026, 12, 20), date(2026, 12, 1), date(2026, 12, 31), date(2028, 3, 15)]
)
def test_twelve_contiguous_monthly_statements_ending_on_end(end):
    s = generate(end).statements
    y, m = divmod(end.year * 12 + end.month - 1 - 11, 12)

    assert len(s) == 12
    assert s[0].period_start == date(y, m + 1, 1)
    assert s[-1].period_end == end
    assert all(b.period_start == a.period_end + timedelta(days=1) for a, b in pairwise(s))
    assert all(st.transactions for st in s)  # even a 1-day month has the salary


def test_balances_chain_and_add_up():
    previous_closing = None
    for st in DATA.statements:
        if previous_closing is not None:
            assert st.opening_balance_paise == previous_closing
        balance = st.opening_balance_paise
        for t in st.transactions:
            sign = 1 if t.direction is Direction.CREDIT else -1
            balance += sign * t.amount_paise
            assert t.balance_paise == balance
        assert st.closing_balance_paise == balance
        previous_closing = st.closing_balance_paise
    assert DATA.statements[0].opening_balance_paise == 12_000_000


@pytest.mark.parametrize("seed", range(20))
def test_balance_never_goes_negative(seed):
    data = generate(END, seed=seed)
    assert all(t.balance_paise >= 0 for s in data.statements for t in s.transactions)


def test_nothing_is_dated_outside_its_statement_or_after_end():
    for st in DATA.statements:
        assert all(st.period_start <= t.txn_date <= st.period_end for t in st.transactions)
    assert max(t.txn_date for t in ROWS) <= END
    assert all(t.amount_paise > 0 for t in ROWS)


def test_narrations_are_short_and_safe_for_the_parser():
    for t in ROWS:
        assert len(t.narration) <= 36, t.narration
        assert t.narration == t.narration.strip() and "  " not in t.narration
        for word in t.narration.split(" "):
            assert parse_amount(word, strict=False) is None, t.narration
            assert parse_date(word) is None, t.narration


def test_each_payee_has_exactly_one_category():
    seen: dict[str, set[Category]] = {}
    for t in ROWS:
        seen.setdefault(payee_key(t.narration, t.direction.value), set()).add(t.category)
    assert {key: cats for key, cats in seen.items() if len(cats) > 1} == {}


def test_story_salary_on_the_1st_every_month():
    salaries = [t for t in ROWS if t.category is Category.SALARY]
    assert [t.txn_date for t in salaries] == [s.period_start for s in DATA.statements]
    assert {t.amount_paise for t in salaries} == {8_500_000}
    assert all(t.direction is Direction.CREDIT for t in salaries)


def test_story_netflix_price_rise_is_under_ten_percent():
    amounts = [t.amount_paise for t in rows_to("NETFLIX")]
    assert amounts[-1] == 69_900
    assert 64_900 in amounts
    assert amounts[-1] / median(amounts) - 1 <= 0.10


def test_story_seven_subscriptions_every_full_month():
    for st in DATA.statements[:-1]:
        for name in SUBSCRIPTIONS:
            assert len(rows_to(name, st.transactions)) == 1, (name, st.period_start)


def test_story_one_emi_a_month():
    for st in DATA.statements[:-1]:
        emis = [t for t in st.transactions if t.category is Category.EMI]
        assert [t.amount_paise for t in emis] == [845_000]


def test_story_friend_lent_more_than_repaid():
    friend = rows_to("ANKIT VERMA")
    lent = sum(t.amount_paise for t in friend if t.direction is Direction.DEBIT)
    repaid = sum(t.amount_paise for t in friend if t.direction is Direction.CREDIT)
    assert (lent, repaid) == (780_000, 350_000)
    assert {t.category for t in friend} == {Category.PERSON_TRANSFER}


def test_story_duplicate_amazon_charge_in_the_current_month():
    charges = [t for t in rows_to("AMAZON", CURRENT.transactions) if t.amount_paise == 129_900]
    assert len(charges) == 2
    assert (charges[1].txn_date - charges[0].txn_date).days <= 2
    assert charges[0].narration != charges[1].narration  # different reference numbers


def test_story_new_fee_only_in_the_current_month():
    def fee_keys(rows):
        return {
            payee_key(t.narration, t.direction.value)
            for t in rows
            if t.category is Category.CHARGES
        }

    earlier = fee_keys(t for s in DATA.statements[:-1] for t in s.transactions)
    new = fee_keys(CURRENT.transactions) - earlier
    assert "debit:DC ANNUAL FEE" in new
    assert sum(1 for t in CURRENT.transactions if "DC FEE" in t.narration) == 1


def test_story_food_pace_is_rising_this_month():
    def food(st):
        return sum(t.amount_paise for t in st.transactions if t.category is Category.FOOD)

    usual = median(
        food(st) / ((st.period_end - st.period_start).days + 1) for st in DATA.statements[-4:-1]
    )
    pace = food(CURRENT) / END.day
    assert pace >= 1.4 * usual


def test_card_bills_match_card_payments():
    payments = [t for t in ROWS if t.category is Category.CARD_PAYMENT]
    paid = 0
    for bill in DATA.card_bills:
        pay_date = bill.due_date - timedelta(days=3)
        assert bill.due_date == bill.statement_date + timedelta(days=20)
        assert bill.minimum_due_paise <= bill.total_due_paise
        matches = [
            t for t in payments if t.txn_date == pay_date and t.amount_paise == bill.total_due_paise
        ]
        assert len(matches) == (1 if pay_date <= END else 0), bill
        paid += pay_date <= END
    assert paid == len(payments)
    latest = {}
    for bill in DATA.card_bills:
        latest[bill.card_label] = bill
    assert any(b.due_date - timedelta(days=3) > END for b in latest.values())


def test_minimum_due_is_five_percent_with_a_floor():
    for bill in DATA.card_bills:
        five = round(bill.total_due_paise / 2000) * 100
        assert bill.minimum_due_paise == min(max(five, 20_000), bill.total_due_paise)


def test_only_last_four_card_digits():
    assert len(DATA.cards) == 2
    assert all(len(c.last4) == 4 and c.last4.isdigit() for c in DATA.cards)
    assert {b.card_label for b in DATA.card_bills} == {c.label for c in DATA.cards}


def test_cards_use_issuer_keys_and_senders():
    assert {(c.label, c.issuer, c.sender) for c in DATA.cards} == {
        ("hdfc-millennia", "hdfc", "statements@hdfc-cards.example"),
        ("icici-amazon-pay", "icici", "statements@icici-cards.example"),
    }


def test_icici_statement_day_is_27():
    days = {b.statement_date.day for b in DATA.card_bills if b.card_label == "icici-amazon-pay"}
    assert days == {27}


@pytest.mark.parametrize("year", [2027, 2028])
def test_some_bill_is_always_upcoming(year):
    """Whatever day the demo is reset, some bill is out and not yet paid."""
    day = date(year, 1, 1)
    while day.year == year:
        bills = generate(day).card_bills
        assert any(b.statement_date <= day < b.due_date - timedelta(days=3) for b in bills), day
        day += timedelta(days=1)


def test_demo_settings_and_budgets():
    assert DATA.account == ACCOUNT == "priya-savings"
    assert DATA.settings == UserSettings(
        liquid_accounts=["priya-savings"], nudge_categories=[Category.FOOD, Category.SHOPPING]
    )
    assert DATA.budgets == {Category.FOOD: 600_000, Category.SHOPPING: 500_000}


@pytest.mark.parametrize("end", [date(2026, 12, 10), date(2027, 2, 27), date(2028, 2, 1)])
def test_moving_end_within_a_month_keeps_earlier_months(end):
    """pdfs on Monday and reset-demo on Tuesday must agree about every finished month."""
    today, tomorrow = generate(end), generate(end + timedelta(days=1))

    assert today.statements[:-1] == tomorrow.statements[:-1]
    current = today.statements[-1].period_start
    assert [b for b in today.card_bills if b.statement_date < current] == [
        b for b in tomorrow.card_bills if b.statement_date < current
    ]


@pytest.mark.parametrize("day", range(11, 29, 3))
def test_food_pace_beats_the_food_budget_by_the_nudge_threshold(day):
    end = date(2027, 5, day)
    data = generate(end)
    spent = sum(t.amount_paise for t in data.statements[-1].transactions if t.category == "food")

    assert spent / day * 31 >= 1.25 * data.budgets[Category.FOOD]


def odd_charges(data):
    """The spec's duplicate and large-charge rules (7.4.7 a and c), to prove none is accidental."""
    rows = [t for s in data.statements for t in s.transactions if t.direction is Direction.DEBIT]
    duplicates, large = [], []
    earlier: dict[str, list[int]] = {}
    for i, t in enumerate(rows):
        key = payee_key(t.narration, t.direction.value)
        for u in rows[i + 1 :]:
            if (u.txn_date - t.txn_date).days > 2:
                break
            same = payee_key(u.narration, u.direction.value) == key
            if same and u.amount_paise == t.amount_paise:
                duplicates.append((t.narration, u.narration))
        seen = earlier.setdefault(key, [])
        if len(seen) >= 3 and t.amount_paise > 3 * median(seen):
            large.append(t.narration)
        seen.append(t.amount_paise)
    return duplicates, large


@pytest.mark.parametrize("seed", range(10))
@pytest.mark.parametrize("end", [date(2026, 12, 20), date(2027, 6, 30), date(2028, 3, 1)])
def test_the_only_odd_charges_are_the_planted_ones(seed, end):
    duplicates, large = odd_charges(generate(end, seed))

    assert large == []
    assert len(duplicates) == 1
    assert all("/AMAZON" in n for n in duplicates[0])
