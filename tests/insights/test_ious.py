from datetime import date

from paisa_pilot.insights.ious import (
    Iou,
    Repayment,
    apply_ious,
    counterparty,
    iou_statuses,
    owed_total,
)
from paisa_pilot.insights.spending import OWED_TO_ME, counts_as_spending

OUT = "UPI/DR/111/ANKIT VERMA"
BACK = "UPI/CR/222/ANKIT VERMA"
LENT_ON = date(2026, 8, 14)


def lent(txn, rupees=6000, day=LENT_ON):
    return txn(day, rupees, "person_transfer", narration=OUT)


def repaid(txn, day, rupees, narration=BACK):
    return txn(day, rupees, "person_transfer", narration=narration, direction="credit")


def iou(debit, iou_id=1, kind="lent", owed_paise=None):
    owed = debit.amount_paise if owed_paise is None else owed_paise
    return Iou(iou_id, debit.id, kind, owed, "Ankit", None)


def test_counterparty_ignores_direction_and_channel(txn):
    assert counterparty(lent(txn)) == counterparty(repaid(txn, LENT_ON, 1)) == "ANKIT VERMA"


def test_lent_outstanding_after_confirmed_repayment(txn):
    debit, credit = lent(txn), repaid(txn, date(2026, 9, 2), 2000)
    [status] = iou_statuses([iou(debit)], [Repayment(1, credit.id, 2_000_00)], [debit, credit])
    assert (status.repaid_paise, status.outstanding_paise) == (2_000_00, 4_000_00)
    assert (status.lent_on, status.account, status.counterparty) == (LENT_ON, "a", "ANKIT VERMA")
    assert [(r.txn_id, r.amount_paise) for r in status.repayments] == [(credit.id, 2_000_00)]


def test_later_credits_from_same_person_are_suggested(txn):
    debit = lent(txn)
    first, second = repaid(txn, date(2026, 9, 2), 2000), repaid(txn, date(2026, 10, 9), 1500)
    [status] = iou_statuses(
        [iou(debit)], [Repayment(1, first.id, 2_000_00)], [debit, first, second]
    )
    [suggestion] = status.suggestions
    assert (suggestion.txn_id, suggestion.unused_paise) == (second.id, 1_500_00)
    assert suggestion.key == f"repayment:1:{second.id}"


def test_no_suggestions_for_credits_before_lending_or_from_others(txn):
    debit = lent(txn)
    early = repaid(txn, date(2026, 8, 1), 500)
    other = repaid(txn, date(2026, 9, 1), 500, narration="UPI/CR/333/RAHUL SINGH")
    salary = txn(
        date(2026, 9, 1), 85000, "salary", narration="NEFT/CR/1/ACME SALARY", direction="credit"
    )
    [status] = iou_statuses([iou(debit)], [], [debit, early, other, salary])
    assert status.suggestions == ()


def test_dismissed_suggestion_is_hidden(txn):
    debit, credit = lent(txn), repaid(txn, date(2026, 9, 2), 2000)
    [status] = iou_statuses([iou(debit)], [], [debit, credit], {f"repayment:1:{credit.id}"})
    assert status.suggestions == ()


def test_settled_iou_has_no_suggestions(txn):
    debit = lent(txn)
    paid, extra = repaid(txn, date(2026, 9, 2), 6000), repaid(txn, date(2026, 9, 9), 100)
    [status] = iou_statuses([iou(debit)], [Repayment(1, paid.id, 6_000_00)], [debit, paid, extra])
    assert status.outstanding_paise == 0
    assert status.suggestions == ()


def test_one_credit_shared_by_two_ious(txn):
    first, second = lent(txn), lent(txn, 1800, date(2026, 8, 20))
    credit = repaid(txn, date(2026, 9, 2), 3000)
    statuses = iou_statuses(
        [iou(first, 1), iou(second, 2)],
        [Repayment(1, credit.id, 2_000_00)],
        [first, second, credit],
    )
    by_id = {s.iou.id: s for s in statuses}
    assert by_id[1].suggestions == ()  # already confirmed for this IOU
    [suggestion] = by_id[2].suggestions
    assert suggestion.unused_paise == 1_000_00
    assert [s.iou.id for s in statuses] == [2, 1]  # newest lent first


def test_iou_without_its_debit_is_skipped(txn):
    debit = lent(txn)
    assert iou_statuses([iou(debit)], [], []) == []


def test_owed_total(txn):
    first, second = lent(txn), lent(txn, 1800, date(2026, 8, 20))
    credit = repaid(txn, date(2026, 9, 2), 2000)
    statuses = iou_statuses(
        [iou(first, 1), iou(second, 2)],
        [Repayment(1, credit.id, 2_000_00)],
        [first, second, credit],
    )
    assert owed_total(statuses) == 4_000_00 + 1_800_00


def test_apply_ious_lent_leaves_spending(txn):
    debit = lent(txn)
    [row] = apply_ious([debit], [iou(debit)], [])
    assert (row.id, row.category, row.amount_paise) == (debit.id, OWED_TO_ME, 6_000_00)
    assert not counts_as_spending(row, True)


def test_apply_ious_split_keeps_own_share(txn):
    debit = lent(txn, 1800)
    rows = apply_ious([debit], [iou(debit, kind="split", owed_paise=900_00)], [])
    assert [(r.id, r.category, r.amount_paise) for r in rows] == [
        (debit.id, OWED_TO_ME, 900_00),
        (debit.id, "person_transfer", 900_00),
    ]
    assert sum(r.amount_paise for r in rows if counts_as_spending(r, True)) == 900_00


def test_apply_ious_confirmed_repayment_is_not_income(txn):
    debit, credit = lent(txn), repaid(txn, date(2026, 9, 2), 2000)
    other = txn(date(2026, 9, 3), 50, "food")
    rows = apply_ious([debit, credit, other], [iou(debit)], [Repayment(1, credit.id, 1_500_00)])
    assert [(r.category, r.amount_paise, r.direction) for r in rows] == [
        (OWED_TO_ME, 6_000_00, "debit"),
        (OWED_TO_ME, 1_500_00, "credit"),
        ("person_transfer", 500_00, "credit"),
        ("food", 50_00, "debit"),
    ]
