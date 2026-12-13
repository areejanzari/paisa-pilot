from datetime import date

from paisa_pilot.cardbills.status import Card, StoredBill, bill_statuses, match_payments

HDFC = Card(1, "hdfc-millennia", "hdfc", "4821", ("statements@hdfc-cards.example",), "HDFC")
NOV = StoredBill(
    10, 1, date(2026, 11, 12), date(2026, 12, 2), 1_845_000, 92_000, date(2026, 11, 12)
)
PAY = "BILLDESK/123456789012/HDFC CARD"
BEFORE_DUE = date(2026, 11, 28)


def status_of(bills, txns, today=BEFORE_DUE, cards=(HDFC,)):
    return {s.bill_id: s for s in bill_statuses(bills, cards, txns, today)}


def test_payment_after_statement_is_paid_seen(txn):
    paid = txn(date(2026, 11, 29), 18_450, "card_payment", narration=PAY)
    result = status_of([NOV], [paid], today=date(2026, 12, 5))[10]
    assert result.status == "paid_seen"
    assert (result.paid_on, result.paid_paise) == (date(2026, 11, 29), 1_845_000)
    assert result.card == "hdfc-millennia"
    assert (result.issuer, result.last4) == ("hdfc", "4821")


def test_minimum_is_enough(txn):
    enough = txn(date(2026, 11, 20), 920, "card_payment", narration=PAY)
    short = txn(date(2026, 11, 20), 919, "card_payment", narration=PAY)
    assert status_of([NOV], [enough])[10].status == "paid_seen"
    assert status_of([NOV], [short])[10].status == "due"


def test_payment_before_statement_does_not_count(txn):
    early = txn(date(2026, 11, 10), 18_450, "card_payment", narration=PAY)
    assert status_of([NOV], [early])[10].status == "due"


def test_payment_on_statement_day_counts(txn):
    same_day = txn(date(2026, 11, 12), 18_450, "card_payment", narration=PAY)
    assert status_of([NOV], [same_day])[10].status == "paid_seen"


def test_payment_after_next_statement_does_not_count(txn):
    dec = StoredBill(
        11, 1, date(2026, 12, 12), date(2027, 1, 1), 500_000, 25_000, date(2026, 12, 12)
    )
    late = txn(date(2026, 12, 14), 18_450, "card_payment", narration=PAY)
    result = status_of([NOV, dec], [late], today=date(2026, 12, 15))
    assert result[10].status == "past_due"
    assert result[11].status == "paid_seen"


def test_wrong_category_or_word_does_not_count(txn):
    shopping = txn(date(2026, 11, 20), 18_450, "shopping", narration=PAY)
    other_card = txn(date(2026, 11, 20), 18_450, "card_payment", narration="BILLDESK/1/ICICI CARD")
    credit = txn(date(2026, 11, 20), 18_450, "card_payment", narration=PAY, direction="credit")
    assert status_of([NOV], [shopping, other_card, credit])[10].status == "due"


def test_payee_word_is_case_blind(txn):
    lower = txn(date(2026, 11, 20), 18_450, "card_payment", narration="neft/hdfc card bill")
    assert status_of([NOV], [lower])[10].status == "paid_seen"


def test_one_debit_pays_one_bill(txn):
    second = Card(2, "hdfc-regalia", "hdfc", "5555", ("statements@hdfc-cards.example",), "HDFC")
    other = StoredBill(
        20, 2, date(2026, 11, 12), date(2026, 12, 2), 1_845_000, 92_000, date(2026, 11, 12)
    )
    both = "BILLDESK/HDFC CARD 4821 5555"  # could pay either card
    paid = txn(date(2026, 11, 29), 18_450, "card_payment", narration=both)
    result = status_of([NOV, other], [paid], cards=(HDFC, second))
    assert sorted(s.status for s in result.values()) == ["due", "paid_seen"]
    assert match_payments([NOV, other], {1: HDFC, 2: second}, [paid]) == {10: paid}


def test_past_due_and_days_left():
    assert status_of([NOV], [], today=date(2026, 12, 5))[10].status == "past_due"
    result = status_of([NOV], [], today=date(2026, 11, 28))[10]
    assert (result.status, result.days_left) == ("due", 4)
    assert status_of([NOV], [], today=date(2026, 12, 2))[10].status == "due"


def test_zero_bill_is_nothing_due(txn):
    zero = StoredBill(30, 1, date(2026, 11, 12), date(2026, 12, 2), 0, 0, date(2026, 11, 12))
    paid = txn(date(2026, 11, 29), 18_450, "card_payment", narration=PAY)
    result = status_of([zero], [paid], today=date(2026, 12, 5))[30]
    assert result.status == "nothing_due"
    assert result.paid_on is None


def test_no_minimum_needs_total(txn):
    bill = StoredBill(
        40, 1, date(2026, 11, 12), date(2026, 12, 2), 1_845_000, None, date(2026, 11, 12)
    )
    short = txn(date(2026, 11, 20), 18_449, "card_payment", narration=PAY)
    full = txn(date(2026, 11, 20), 18_450, "card_payment", narration=PAY)
    assert status_of([bill], [short])[40].status == "due"
    assert status_of([bill], [full])[40].status == "paid_seen"


def test_sorted_by_due_date():
    dec = StoredBill(
        11, 1, date(2026, 12, 12), date(2027, 1, 1), 500_000, 25_000, date(2026, 12, 12)
    )
    result = bill_statuses([dec, NOV], [HDFC], [], BEFORE_DUE)
    assert [s.bill_id for s in result] == [10, 11]


def test_two_cards_same_word_need_the_card_digits(txn):
    """Two HDFC cards both pay to 'HDFC': a payment only counts for the card whose last
    four digits it names. Otherwise it is left unmatched rather than guessed."""
    a = Card(1, "hdfc-a", "hdfc", "1111", ("s@hdfc-cards.example",), "HDFC")
    b = Card(2, "hdfc-b", "hdfc", "2222", ("s@hdfc-cards.example",), "HDFC")
    bill_a = StoredBill(1, 1, date(2026, 11, 12), date(2026, 12, 5), 5_000_000, 250_000, None)
    bill_b = StoredBill(2, 2, date(2026, 11, 12), date(2026, 12, 1), 300_000, 15_000, None)
    named = txn(date(2026, 11, 20), 50_000, "card_payment", narration="HDFC CARD 1111 PAYMENT")
    vague = txn(date(2026, 11, 21), 3_000, "card_payment", narration="HDFC CARD PAYMENT")

    result = status_of([bill_a, bill_b], [named, vague], cards=(a, b))

    assert (result[1].status, result[1].paid_on) == ("paid_seen", date(2026, 11, 20))
    assert result[2].status == "due"
