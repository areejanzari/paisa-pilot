from dataclasses import replace
from datetime import date

import pytest

from paisa_pilot.insights.data import (
    display_name,
    merchant_label,
    month_end,
    month_start,
    previous_months,
)


def test_month_helpers():
    assert month_start(date(2026, 12, 9)) == date(2026, 12, 1)
    assert month_end(date(2028, 2, 3)) == date(2028, 2, 29)
    assert month_end(date(2026, 12, 31)) == date(2026, 12, 31)
    assert previous_months(date(2026, 2, 1), 3) == [
        date(2026, 1, 1),
        date(2025, 12, 1),
        date(2025, 11, 1),
    ]


@pytest.mark.parametrize(
    "narration, direction, label",
    [
        ("UPI/DR/123456789012/SWIGGY", "debit", "SWIGGY"),
        ("BILLDESK/123456789012/HDFC CARD", "debit", "HDFC CARD"),
        ("ACH/DR/123456789012/BAJAJ FINANCE", "debit", "BAJAJ FINANCE"),
        ("SMS ALERT CHGS/123456789012", "debit", "SMS ALERT CHGS"),
        ("NEFT/CR/123456789012/ACME SALARY", "credit", "ACME SALARY"),
        ("UPI/DR/123", "debit", "UPI DR"),
    ],
)
def test_merchant_label(narration, direction, label):
    assert merchant_label(narration, direction) == label


def test_txn_payee_key_ignores_reference_numbers(txn):
    one = txn(date(2026, 12, 1), 10, "food", narration="UPI/DR/111/SWIGGY")
    two = txn(date(2026, 12, 2), 10, "food", narration="UPI/DR/222/SWIGGY")
    assert one.payee_key == two.payee_key == "debit:UPI DR SWIGGY"


def test_display_name_prefers_the_stored_name(txn):
    plain = txn(date(2026, 12, 1), 10, "food", narration="UPI/DR/111/SWIGGY")
    assert display_name(plain) == "SWIGGY"
    assert display_name(replace(plain, payee_name="Swiggy")) == "Swiggy"
