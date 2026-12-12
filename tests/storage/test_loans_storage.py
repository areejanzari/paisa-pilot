from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from paisa_pilot.storage.loans import (
    add_loan,
    delete_loan,
    dismiss,
    dismissed_keys,
    list_loans,
    update_loan,
)

pytestmark = pytest.mark.integration

FIELDS = dict(
    payee_key="debit:ACH DR TEST LENDER",
    lender="Test Lender",
    kind="personal",
    purpose=None,
    rate_bps=1200,
    outstanding_paise=100_000_00,
    remaining_months=11,
    emi_paise=10_000_00,
    as_of=date(2026, 12, 1),
)


def test_loan_round_trip(conn):
    loan = add_loan(conn, **FIELDS)
    assert loan.lender == "Test Lender" and loan.id > 0
    assert loan in list_loans(conn)
    changed = update_loan(conn, loan.id, **{**FIELDS, "rate_bps": 1050})
    assert changed.rate_bps == 1050 and changed.id == loan.id
    assert update_loan(conn, 10**9, **FIELDS) is None
    assert delete_loan(conn, loan.id)
    assert not delete_loan(conn, loan.id)
    assert loan.id not in [item.id for item in list_loans(conn)]


def test_one_loan_per_payee(conn):
    add_loan(conn, **FIELDS)
    with pytest.raises(IntegrityError):
        add_loan(conn, **FIELDS)


def test_dismiss_is_remembered_once(conn):
    dismiss(conn, "duplicate:1")
    dismiss(conn, "duplicate:1")
    assert "duplicate:1" in dismissed_keys(conn)
