"""Loans: interest left, payoff month, and prepaying side by side with investing.

Both sides of the comparison are shown with their assumptions. Nothing here recommends
one over the other, and nothing suggests taking a loan.
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MAX_MONTHS = 1200
CHECK_TOLERANCE_MONTHS = 1
BPS_PER_MONTH = 120_000  # basis points a year -> a fraction per month: rate_bps / 120000


@dataclass(frozen=True)
class Payoff:
    months: int
    interest_paise: int


@dataclass(frozen=True)
class LoanTerms:
    id: int
    payee_key: str
    lender: str
    kind: str
    purpose: str | None
    rate_bps: int  # 10.5% a year = 1050
    outstanding_paise: int
    remaining_months: int  # as the owner entered it
    emi_paise: int
    as_of: date  # the day the outstanding amount was true


@dataclass(frozen=True)
class LoanStatus:
    terms: LoanTerms
    months_left: int
    payoff_month: date
    interest_left_paise: int
    check_figures: bool  # the entered months and the worked-out months disagree


@dataclass(frozen=True)
class PrepayComparison:
    prepay_paise: int
    loan_rate_bps: int
    interest_saved_paise: int
    months_saved: int
    loan_closed: bool
    return_rate_bps: int
    invest_months: int
    invest_value_paise: int
    invest_growth_paise: int


def monthly_interest(balance_paise: int, rate_bps: int) -> int:
    """One month's interest, rounded half up to the paise."""
    return (balance_paise * rate_bps * 2 + BPS_PER_MONTH) // (2 * BPS_PER_MONTH)


def payoff(outstanding_paise: int, rate_bps: int, emi_paise: int) -> Payoff:
    """Months to pay off and the interest paid, month by month (the last EMI may be smaller)."""
    if emi_paise <= monthly_interest(outstanding_paise, rate_bps):
        raise ValueError("the EMI does not cover the monthly interest")
    balance, months, interest = outstanding_paise, 0, 0
    while balance > 0:
        if months == MAX_MONTHS:
            raise ValueError("the loan would take more than 100 years to pay off")
        charged = monthly_interest(balance, rate_bps)
        interest += charged
        balance += charged - emi_paise
        months += 1
    return Payoff(months, interest)


def add_months(month: date, n: int) -> date:
    index = month.year * 12 + month.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


def loan_status(terms: LoanTerms) -> LoanStatus:
    result = payoff(terms.outstanding_paise, terms.rate_bps, terms.emi_paise)
    return LoanStatus(
        terms=terms,
        months_left=result.months,
        payoff_month=add_months(terms.as_of.replace(day=1), result.months),
        interest_left_paise=result.interest_paise,
        check_figures=abs(result.months - terms.remaining_months) > CHECK_TOLERANCE_MONTHS,
    )


def prepay_comparison(
    terms: LoanTerms, prepay_paise: int, return_rate_bps: int
) -> PrepayComparison:
    """Prepay now and keep the EMI, next to investing the same amount for the same months."""
    if prepay_paise <= 0:
        raise ValueError("the prepay amount must be more than zero")
    if prepay_paise > terms.outstanding_paise:
        raise ValueError("the prepay amount is more than the outstanding")
    before = payoff(terms.outstanding_paise, terms.rate_bps, terms.emi_paise)
    remaining = terms.outstanding_paise - prepay_paise
    after = payoff(remaining, terms.rate_bps, terms.emi_paise) if remaining else Payoff(0, 0)

    growth = (1 + Decimal(return_rate_bps) / BPS_PER_MONTH) ** before.months
    value = int((Decimal(prepay_paise) * growth).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return PrepayComparison(
        prepay_paise=prepay_paise,
        loan_rate_bps=terms.rate_bps,
        interest_saved_paise=before.interest_paise - after.interest_paise,
        months_saved=before.months - after.months,
        loan_closed=remaining == 0,
        return_rate_bps=return_rate_bps,
        invest_months=before.months,
        invest_value_paise=value,
        invest_growth_paise=value - prepay_paise,
    )
