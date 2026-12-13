from datetime import date

import pytest

from paisa_pilot.cardbills.email import parse_email
from paisa_pilot.cardbills.errors import REASONS, Unreadable
from paisa_pilot.cardbills.reader import (
    ISSUERS,
    BillFigures,
    find_last4,
    parse_amount,
    parse_date,
    read_figures,
)

EMAIL_DAY = date(2026, 11, 12)
GOOD = (
    "Statement Date: 12/11/2026 Total Amount Due: Rs. 18,450.00 "
    "Minimum Amount Due: Rs. 920.00 Payment Due Date: 02/12/2026"
)


def unreadable(text: str, received_on: date = EMAIL_DAY) -> str:
    with pytest.raises(Unreadable) as caught:
        read_figures(text, received_on)
    assert caught.value.reason in REASONS
    return caught.value.reason


@pytest.mark.parametrize(
    "name, expected",
    [
        ("hdfc", BillFigures("4821", date(2026, 11, 12), date(2026, 12, 2), 1_845_000, 92_000)),
        ("sbi", BillFigures("1122", date(2026, 12, 2), date(2026, 12, 22), 621_050, 31_000)),
        ("icici", BillFigures("3307", date(2026, 11, 24), date(2026, 12, 14), 1_200_000, 60_000)),
        ("axis", BillFigures("7788", date(2026, 12, 16), date(2027, 1, 5), 305_075, 20_000)),
        ("other", BillFigures(None, None, date(2026, 12, 20), 249_900, 12_500)),
    ],
)
def test_golden_emails(golden, name, expected):
    email = parse_email(golden(name))
    assert email.verified is True
    assert read_figures(email.text, email.received_on) == expected


@pytest.mark.parametrize(
    "text, paise",
    [
        ("Rs. 18,450.00", 1_845_000),
        ("Rs.200", 20_000),
        ("INR 12,000", 1_200_000),
        ("₹ 6,210.50", 621_050),
        ("Rs 2,499.5", 249_950),
        ("Rs. 1,250.00 Cr", 0),
        ("18,450.00", None),
    ],
)
def test_parse_amount(text, paise):
    assert parse_amount(text) == paise


@pytest.mark.parametrize(
    "text, day",
    [
        ("05/12/2026", date(2026, 12, 5)),
        ("05-12-2026", date(2026, 12, 5)),
        ("05.12.2026", date(2026, 12, 5)),
        ("22 Dec 2026", date(2026, 12, 22)),
        ("22-Dec-2026", date(2026, 12, 22)),
        ("22 Dec, 2026", date(2026, 12, 22)),
        ("22 December 2026", date(2026, 12, 22)),
        ("December 14, 2026", date(2026, 12, 14)),
        ("Dec 14, 2026", date(2026, 12, 14)),
        ("31/02/2026", None),
        ("soon", None),
    ],
)
def test_parse_date(text, day):
    assert parse_date(text) == day


def test_numeric_dates_are_day_first():
    figures = read_figures(GOOD.replace("02/12/2026", "05/12/2026"), EMAIL_DAY)
    assert figures.due_date == date(2026, 12, 5)


def test_find_last4():
    assert find_last4("card ending 4821") == "4821"
    assert find_last4("card ending in 4821") == "4821"
    assert find_last4("Card No XXXX XXXX XXXX 1122") == "1122"
    assert find_last4("4XXXXXXXXXXX3307") == "3307"
    assert find_last4("card **** 7788 statement") == "7788"
    assert find_last4("no digits here, Rs. 4,821.00") is None


def test_two_different_card_numbers():
    assert unreadable(GOOD + " card ending 4821 and card ending 9999") == "conflicting_figures"


def test_amount_needs_currency():
    assert unreadable(GOOD.replace("Rs. 18,450.00", "18,450.00")) == "no_bill_figures"


def test_credit_balance_is_zero():
    text = "Total Amount Due: Rs. 1,250.00 Cr Payment Due Date: 02/12/2026"
    figures = read_figures(text, EMAIL_DAY)
    assert (figures.total_paise, figures.minimum_paise) == (0, 0)


def test_two_different_totals():
    assert unreadable(GOOD + " Total Amount Due: Rs. 18,000.00") == "conflicting_figures"


def test_same_total_twice_is_fine():
    figures = read_figures(GOOD + " Total Amount Due: Rs. 18,450.00", EMAIL_DAY)
    assert figures.total_paise == 1_845_000


def test_minimum_above_total():
    assert unreadable(GOOD.replace("Rs. 920.00", "Rs. 20,000.00")) == "figures_dont_add_up"


def test_due_date_far_from_email():
    assert unreadable(GOOD, received_on=date(2026, 9, 20)) == "figures_dont_add_up"
    assert unreadable(GOOD, received_on=date(2026, 12, 20)) == "figures_dont_add_up"


def test_statement_after_due_date():
    assert unreadable(GOOD.replace("12/11/2026", "05/12/2026")) == "figures_dont_add_up"


def test_header_row_layout_is_not_read():
    text = (
        "Total Amount Due Minimum Amount Due Payment Due Date Rs. 18,450.00 Rs. 920.00 02/12/2026"
    )
    assert unreadable(text) == "no_bill_figures"


def test_promotional_email():
    text = "You have earned 1,250 reward points this month! Redeem them for Rs. 500 vouchers."
    assert unreadable(text) == "no_bill_figures"


def test_missing_due_date():
    assert unreadable("Total Amount Due: Rs. 18,450.00") == "no_bill_figures"


def test_missing_minimum_is_none():
    text = "Total Amount Due: Rs. 18,450.00 Payment Due Date: 02/12/2026"
    assert read_figures(text, EMAIL_DAY).minimum_paise is None


def test_issuers():
    assert {key: i.payee_match for key, i in ISSUERS.items()} == {
        "hdfc": "HDFC",
        "sbi": "SBI",
        "icici": "ICICI",
        "axis": "AXIS",
        "other": None,
    }


@pytest.mark.parametrize(
    "text",
    [
        "Payment Due Date: 02/12/2026. Minimum Amount Due Total Amount Due "
        "Rs. 920.00 Rs. 18,450.00",
        "Statement Date Payment Due Date 12/11/2026 02/12/2026 Total Amount Due Rs. 18,450.00",
        "Total Amount Due: Rs. 18,450.00 Payment Due Date: 02/12/2026 | "
        "Total Amount Due Minimum Amount Due | Rs. 18,450.00 Rs. 920.00",
    ],
)
def test_any_row_of_labels_makes_the_email_unreadable(text):
    assert unreadable(text) == "no_bill_figures"


def test_a_number_without_currency_is_not_skipped_over():
    text = (
        "Total Amount Due 18,450.00 Rs. 920 Minimum Amount Due Rs. 920 Payment Due Date: 02/12/2026"
    )
    assert unreadable(text) == "no_bill_figures"
