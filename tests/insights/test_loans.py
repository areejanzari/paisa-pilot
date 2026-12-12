from dataclasses import replace
from datetime import date

import pytest

from paisa_pilot.insights.loans import (
    LoanTerms,
    Payoff,
    loan_status,
    monthly_interest,
    payoff,
    prepay_comparison,
)

# ₹1,00,000 at 12% a year with an EMI of ₹10,000, as of 1 Dec 2026.
TERMS = LoanTerms(
    id=1,
    payee_key="debit:ACH DR BANK",
    lender="Bank",
    kind="personal",
    purpose=None,
    rate_bps=1200,
    outstanding_paise=100_000_00,
    remaining_months=11,
    emi_paise=10_000_00,
    as_of=date(2026, 12, 1),
)


def test_monthly_interest():
    assert monthly_interest(100_000_00, 1200) == 1000_00
    assert monthly_interest(1, 1200) == 0
    assert monthly_interest(50, 1200) == 1  # 0.5 paise rounds up


def test_payoff():
    assert payoff(100_000_00, 1200, 10_000_00) == Payoff(11, 5_898_48)
    assert payoff(80_000_00, 1200, 10_000_00) == Payoff(9, 3_809_54)


def test_emi_must_cover_interest():
    with pytest.raises(ValueError, match="does not cover"):
        payoff(100_000_00, 1200, 1000_00)
    with pytest.raises(ValueError):
        payoff(100_000_00, 1200, 0)


def test_zero_rate_loan():
    assert payoff(100_000_00, 0, 30_000_00) == Payoff(4, 0)


def test_loan_status():
    s = loan_status(TERMS)
    assert (s.months_left, s.interest_left_paise, s.payoff_month, s.check_figures) == (
        11,
        5_898_48,
        date(2027, 11, 1),
        False,
    )
    assert s.terms == TERMS
    assert loan_status(replace(TERMS, remaining_months=12)).check_figures is False
    assert loan_status(replace(TERMS, remaining_months=24)).check_figures is True


def test_prepay_comparison():
    c = prepay_comparison(TERMS, 20_000_00, 800)
    assert (c.prepay_paise, c.loan_rate_bps, c.return_rate_bps) == (20_000_00, 1200, 800)
    assert (c.interest_saved_paise, c.months_saved, c.loan_closed) == (2_088_94, 2, False)
    assert (c.invest_months, c.invest_value_paise, c.invest_growth_paise) == (
        11,
        21_516_55,
        1_516_55,
    )


def test_prepay_whole_outstanding_closes_the_loan():
    c = prepay_comparison(TERMS, 100_000_00, 800)
    assert (c.interest_saved_paise, c.months_saved, c.loan_closed) == (5_898_48, 11, True)


@pytest.mark.parametrize("amount", [0, -1, 100_000_01])
def test_prepay_bad_amounts(amount):
    with pytest.raises(ValueError):
        prepay_comparison(TERMS, amount, 800)
