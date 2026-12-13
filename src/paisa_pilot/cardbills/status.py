"""Is a card bill paid? Worked out from the bank statements each time it is asked, so it
always agrees with the latest upload. Pure: no database here."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from paisa_pilot.categoriser import Category
from paisa_pilot.insights.data import Txn


@dataclass(frozen=True)
class Card:
    id: int
    label: str
    issuer: str  # a key of reader.ISSUERS
    last4: str  # only ever the last four digits
    senders: tuple[str, ...]  # approved addresses, lower-case
    payee_match: str  # the word a payment to this card shows in a bank statement


@dataclass(frozen=True)
class StoredBill:
    id: int
    card_id: int
    statement_date: date
    due_date: date
    total_paise: int
    minimum_paise: int | None
    received_on: date


@dataclass(frozen=True)
class BillStatus:
    bill_id: int
    card: str
    issuer: str
    last4: str
    statement_date: date
    due_date: date
    total_paise: int
    minimum_paise: int | None
    status: str  # 'nothing_due', 'paid_seen', 'past_due' or 'due'
    paid_on: date | None
    paid_paise: int | None
    days_left: int  # negative once the due date has passed


def _pays(t: Txn, card: Card, shared_word: bool) -> bool:
    """A card payment naming this card's word. When another card uses the same word, the
    narration must also hold this card's last four digits: a guess could mark the wrong
    card paid."""
    narration = t.narration.upper()
    return (
        t.direction == "debit"
        and t.category == Category.CARD_PAYMENT
        and card.payee_match.upper() in narration
        and (not shared_word or card.last4 in narration)
    )


def match_payments(
    bills: Sequence[StoredBill], cards: Mapping[int, Card], txns: Sequence[Txn]
) -> dict[int, Txn]:
    """Bill id → the debit that paid it.

    A payment counts for a bill when it is a card payment to that card's issuer, dated on or
    after the statement date and before the card's next statement, and at least the minimum
    (the total when there is no minimum). Bills are taken oldest due date first, and each
    debit pays at most one bill.
    """
    next_statement: dict[int, date | None] = {}
    for bill in bills:
        later = [
            b.statement_date
            for b in bills
            if b.card_id == bill.card_id and b.statement_date > bill.statement_date
        ]
        next_statement[bill.id] = min(later, default=None)

    words = Counter(c.payee_match.upper() for c in cards.values())
    payments = sorted(txns, key=lambda t: (t.txn_date, t.id))
    used: set[int] = set()
    paid: dict[int, Txn] = {}
    for bill in sorted(bills, key=lambda b: (b.due_date, b.id)):
        card = cards.get(bill.card_id)
        if card is None or bill.total_paise == 0:
            continue
        needed = bill.total_paise if bill.minimum_paise is None else bill.minimum_paise
        until = next_statement[bill.id]
        for t in payments:
            if (
                t.id not in used
                and _pays(t, card, words[card.payee_match.upper()] > 1)
                and t.txn_date >= bill.statement_date
                and (until is None or t.txn_date < until)
                and t.amount_paise >= needed
            ):
                used.add(t.id)
                paid[bill.id] = t
                break
    return paid


def bill_statuses(
    bills: Sequence[StoredBill], cards: Sequence[Card], txns: Sequence[Txn], today: date
) -> list[BillStatus]:
    by_id = {c.id: c for c in cards}
    paid = match_payments(bills, by_id, txns)
    result = []
    for bill in sorted(bills, key=lambda b: (b.due_date, b.id)):
        card = by_id.get(bill.card_id)
        if card is None:
            continue
        payment = paid.get(bill.id)
        if bill.total_paise == 0:
            status = "nothing_due"
        elif payment is not None:
            status = "paid_seen"
        elif bill.due_date < today:
            status = "past_due"
        else:
            status = "due"
        result.append(
            BillStatus(
                bill_id=bill.id,
                card=card.label,
                issuer=card.issuer,
                last4=card.last4,
                statement_date=bill.statement_date,
                due_date=bill.due_date,
                total_paise=bill.total_paise,
                minimum_paise=bill.minimum_paise,
                status=status,
                paid_on=None if payment is None else payment.txn_date,
                paid_paise=None if payment is None else payment.amount_paise,
                days_left=(bill.due_date - today).days,
            )
        )
    return result
