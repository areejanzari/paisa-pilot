from decimal import Decimal

from paisa_pilot.numbercheck import UNVERIFIED, allowed_numbers, answer_problem

BILL = '{"total_rupees": "18450.00", "due_date": "2026-12-14", "days_left": 4}'


def test_plain_number_is_checked():
    note = answer_problem("you spent 920 on Swiggy", ['{"total_rupees": "850.00"}'])
    assert note is not None and "920" in note


def test_small_amount_is_checked():
    note = answer_problem("₹10 on tea", ['{"total_rupees": "850.00"}'])
    assert note is not None and "10" in note


def test_quoted_numbers_pass():
    assert answer_problem("₹18,450 due 14 Dec, in 4 days", [BILL]) is None


def test_counts_and_percent_checked():
    text = "7 subscriptions, 38.5% saved"
    assert answer_problem(text, ['{"count": 7, "savings_rate_pct": "38.5"}']) is None
    note = answer_problem(text, ['{"count": 6, "savings_rate_pct": "38.5"}'])
    assert note is not None and "7" in note


def test_whole_rupee_rounding_passes():
    assert answer_problem("₹18,450", ['{"total_rupees": "18450.40"}']) is None


def test_number_from_question_passes():
    assert answer_problem("You earn ₹50,000.", ["I earn ₹50,000, what's left?"]) is None


def test_shorthand_fails():
    sources = [BILL, '{"x": 18, "y": "1.2"}']
    for text in ("about ₹1.2 lakh", "around 18k"):
        note = answer_problem(text, sources)
        assert note is not None and "shorthand" in note, text


def test_empty_answer():
    assert answer_problem("  ", [BILL]) == "The reply was empty. Answer the question."


def test_allowed_numbers_include_whole_rupee_rounding():
    assert allowed_numbers(['{"a": "18450.50"}']) >= {Decimal("18450.50"), Decimal("18451")}


def test_unverified_wording():
    assert UNVERIFIED == (
        "I couldn't check the figures in my answer against your data, so I didn't send it. "
        "Try asking again."
    )


def test_rs_and_inr_glued_amounts_checked():
    sources = ['{"total_rupees": "850.00"}']
    for text in ("You spent Rs.99999 on Swiggy", "Rs99999 on Swiggy", "INR99999 on Swiggy"):
        note = answer_problem(text, sources)
        assert note is not None and "99999" in note, text
    assert answer_problem("You spent Rs.850 on Swiggy", sources) is None


def test_date_parts_dont_launder_numbers():
    sources = ['{"count": 7}', "How many subscriptions?", "2026-12-13"]
    note = answer_problem("You have 12 subscriptions.", sources)
    assert note is not None and "12" in note
    assert answer_problem("You have 7 subscriptions.", sources) is None


def test_dates_in_answer_checked_against_dates_given():
    for text in (
        "Due 14 Dec.",
        "Due Dec 14.",
        "Due 14th December 2026.",
        "Due on 14 Dec, 2026.",
        "Due 2026-12-14.",
    ):
        assert answer_problem(text, [BILL]) is None, text
    note = answer_problem("Due 15 Dec.", [BILL])
    assert note is not None and "15 Dec" in note
    assert answer_problem("Due 14 Dec 2025.", [BILL]) is not None


def test_month_and_year_from_dates_given():
    sources = ['{"month": "2026-11-01", "spending_rupees": "42300.00"}']
    assert answer_problem("Your November 2026 summary: ₹42,300.", sources) is None
    assert answer_problem("Spending in 2026 was ₹42,300.", sources) is None
    assert answer_problem("Your October 2026 summary.", sources) is not None


def test_may_as_a_word_is_not_a_date():
    assert answer_problem("You may have 7 subscriptions.", ['{"count": 7}']) is None


def test_quoted_dates():
    from datetime import date

    from paisa_pilot.numbercheck import quoted_dates

    sources = ['{"date": "2026-12-03", "other": "2026-11-20"}']
    assert quoted_dates("Rent was paid on 3 Dec.", sources) == (date(2026, 12, 3),)
    assert quoted_dates("No dates here, ₹500.", sources) == ()
    assert quoted_dates("Paid on 2026-11-20 and Dec 3.", sources) == (
        date(2026, 11, 20),
        date(2026, 12, 3),
    )


def test_quoted_dates_skip_whole_months():
    """Review fix 1: naming a month doesn't make every date in it 'quoted'."""
    from paisa_pilot.numbercheck import quoted_dates

    sources = ['{"dates": ["2026-12-03", "2026-12-17", "2026-12-21"]}']
    assert quoted_dates("In December 2026 you spent most on food.", sources) == ()
