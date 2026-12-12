from datetime import date, timedelta

import pytest

from paisa_pilot.insights.odd_charges import odd_charges

START = date(2026, 1, 1)
SINCE = date(2026, 1, 1)


def opening(txn, account="a"):
    """A first row on 1 Jan, so the account has history from then."""
    return txn(START, 10, "groceries", narration="UPI/DR/0/GROCER", account=account)


def test_duplicate_within_two_days(txn):
    first = txn(date(2026, 5, 1), 1299, "shopping", narration="UPI/DR/1/AMAZON")
    second = txn(date(2026, 5, 3), 1299, "shopping", narration="UPI/DR/2/AMAZON")
    [alert] = odd_charges([opening(txn), first, second], SINCE)
    assert (alert.kind, alert.key, alert.txn_id) == (
        "duplicate",
        f"duplicate:{second.id}",
        second.id,
    )
    assert (alert.name, alert.amount_paise, alert.reference_paise) == ("AMAZON", 1299_00, 1299_00)
    late = txn(date(2026, 5, 4), 1299, "shopping", narration="UPI/DR/3/AMAZON")
    assert odd_charges([opening(txn), first, late], SINCE) == []
    other = txn(date(2026, 5, 2), 1299, "shopping", narration="UPI/DR/2/AMAZON", account="b")
    assert odd_charges([opening(txn), first, other], SINCE) == []


def test_three_in_a_row_give_two_alerts(txn):
    rows = [txn(date(2026, 5, d), 50, "food", narration=f"UPI/DR/{d}/TEA") for d in (1, 2, 3)]
    alerts = odd_charges([opening(txn), *rows], SINCE)
    assert sorted(a.txn_id for a in alerts) == [rows[1].id, rows[2].id]


def test_new_fee_needs_ninety_days_of_history(txn):
    fee = txn(START + timedelta(days=94), 499, "charges", narration="DC ANNUAL FEE/123")
    [alert] = odd_charges([opening(txn), fee], SINCE)
    assert (alert.kind, alert.key, alert.reference_paise) == ("new_fee", f"new_fee:{fee.id}", None)
    early = txn(START + timedelta(days=30), 499, "charges", narration="DC ANNUAL FEE/123")
    assert "new_fee" not in [a.kind for a in odd_charges([opening(txn), early], SINCE)]


def test_a_fee_seen_before_is_not_new(txn):
    rows = [
        opening(txn),
        txn(date(2026, 4, 1), 17.70, "charges", narration="SMS ALERT CHGS/1"),
        txn(date(2026, 7, 1), 17.70, "charges", narration="SMS ALERT CHGS/2"),
    ]
    alerts = odd_charges(rows, since=date(2026, 7, 1))
    assert "new_fee" not in [a.kind for a in alerts]


def test_charges_above_usual(txn):
    rows = [opening(txn)] + [
        txn(date(2026, m, 28), 10, "charges", narration=f"SMS ALERT CHGS/{m}") for m in (9, 10, 11)
    ]
    rows.append(txn(date(2026, 12, 5), 18, "charges", narration="SMS ALERT CHGS/12"))
    [alert] = [a for a in odd_charges(rows, date(2026, 12, 1)) if a.kind == "charges_above_usual"]
    assert (alert.key, alert.account, alert.txn_date) == (
        "charges:a:2026-12",
        "a",
        date(2026, 12, 5),
    )
    assert (alert.amount_paise, alert.reference_paise, alert.txn_id) == (18_00, 10_00, None)
    calm = [r for r in rows if r.txn_date.month != 12]
    assert odd_charges(calm, date(2026, 12, 1)) == []


def test_quarterly_fee_is_not_above_usual(txn):
    rows = [opening(txn)] + [
        txn(date(2026, m, 28), 17.70, "charges", narration=f"SMS ALERT CHGS/{m}")
        for m in (3, 6, 9, 12)
    ]
    assert odd_charges(rows, date(2026, 6, 1)) == []


def test_charges_above_usual_needs_three_months_of_history(txn):
    rows = [
        txn(date(2026, 10, 15), 10, "groceries", narration="UPI/DR/0/GROCER"),
        txn(date(2026, 12, 5), 18, "charges", narration="SMS ALERT CHGS/2"),
    ]
    assert "charges_above_usual" not in [a.kind for a in odd_charges(rows, date(2026, 12, 1))]


def test_large_charge(txn):
    earlier = [
        txn(date(2026, 2, d), 100, "shopping", narration=f"UPI/DR/{d}/SHOP") for d in (1, 10, 20)
    ]
    big = txn(date(2026, 3, 1), 301, "shopping", narration="UPI/DR/9/SHOP")
    [alert] = odd_charges([opening(txn), *earlier, big], SINCE)
    assert (alert.kind, alert.key, alert.reference_paise) == ("large", f"large:{big.id}", 100_00)
    just = txn(date(2026, 3, 1), 300, "shopping", narration="UPI/DR/9/SHOP")
    assert odd_charges([opening(txn), *earlier, just], SINCE) == []
    assert odd_charges([opening(txn), *earlier[1:], big], SINCE) == []


def test_since_and_dismissed_filter(txn):
    first = txn(date(2026, 5, 1), 1299, "shopping", narration="UPI/DR/1/AMAZON")
    second = txn(date(2026, 5, 2), 1299, "shopping", narration="UPI/DR/2/AMAZON")
    rows = [opening(txn), first, second]
    assert odd_charges(rows, since=date(2026, 5, 3)) == []
    assert odd_charges(rows, SINCE, dismissed={f"duplicate:{second.id}"}) == []


def test_credits_never_alert(txn):
    rows = [
        opening(txn),
        txn(date(2026, 5, 1), 500, "refund", narration="UPI/CR/1/SHOP", direction="credit"),
        txn(date(2026, 5, 2), 500, "refund", narration="UPI/CR/2/SHOP", direction="credit"),
    ]
    assert odd_charges(rows, SINCE) == []


def test_priya_only_planted_alerts(priya):
    end = date(2026, 12, 20)
    txns, *_ = priya(end)
    alerts = odd_charges(txns, since=date(2026, 11, 1))
    assert sorted(a.kind for a in alerts) == ["duplicate", "new_fee", "new_fee"]
    duplicate = next(a for a in alerts if a.kind == "duplicate")
    assert duplicate.name == "AMAZON" and duplicate.amount_paise == 1_299_00


@pytest.mark.parametrize("end", [date(2026, 10, 5), date(2027, 1, 10), date(2026, 7, 3)])
def test_priya_quarter_months_have_no_false_alerts(priya, end):
    txns, *_ = priya(end)
    alerts = odd_charges(txns, since=previous_month_start(end))
    assert sorted(a.kind for a in alerts) == ["duplicate", "new_fee", "new_fee"]


def previous_month_start(day):
    first = day.replace(day=1)
    return (first - timedelta(days=1)).replace(day=1)
