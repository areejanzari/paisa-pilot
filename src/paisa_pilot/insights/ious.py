"""Who owes me: transfers the owner marked as lent or split, and the repayments they confirmed."""

from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date

from paisa_pilot.insights.data import Txn, merchant_label
from paisa_pilot.insights.spending import OWED_TO_ME


@dataclass(frozen=True)
class Iou:
    id: int
    txn_id: int  # the person_transfer debit
    kind: str  # 'lent' (the whole amount) or 'split' (part of it)
    owed_paise: int
    person: str  # typed by the owner
    note: str | None


@dataclass(frozen=True)
class Repayment:
    iou_id: int
    txn_id: int  # the credit
    amount_paise: int


@dataclass(frozen=True)
class RepaymentLine:
    txn_id: int
    txn_date: date
    amount_paise: int


@dataclass(frozen=True)
class Suggestion:
    """A later credit from the same person, not yet confirmed as a repayment."""

    txn_id: int
    txn_date: date
    account: str
    credit_paise: int
    unused_paise: int  # what is left of the credit after repayments already confirmed
    key: str  # 'repayment:<iou id>:<txn id>', for dismissing


@dataclass(frozen=True)
class IouStatus:
    iou: Iou
    lent_on: date
    account: str
    counterparty: str
    repaid_paise: int
    outstanding_paise: int
    repayments: tuple[RepaymentLine, ...]
    suggestions: tuple[Suggestion, ...]


def counterparty(t: Txn) -> str:
    """The person's part of the narration. The payee key can't be used: it holds the direction,
    and the channel words differ ('UPI DR ...' out, 'UPI CR ...' back)."""
    return merchant_label(t.narration, t.direction)


def unused_paise(credit: Txn, repayments: Sequence[Repayment]) -> int:
    """The credit's amount minus every repayment confirmed on it, for any IOU."""
    used = sum(r.amount_paise for r in repayments if r.txn_id == credit.id)
    return credit.amount_paise - used


def iou_statuses(
    ious: Sequence[Iou],
    repayments: Sequence[Repayment],
    txns: Sequence[Txn],
    dismissed: Collection[str] = (),
) -> list[IouStatus]:
    """Newest lent first. An IOU whose debit isn't in `txns` is skipped."""
    by_id = {t.id: t for t in txns}
    credits = [t for t in txns if t.direction == "credit"]
    result = []
    for iou in ious:
        debit = by_id.get(iou.txn_id)
        if debit is None:
            continue
        person = counterparty(debit)
        mine = [r for r in repayments if r.iou_id == iou.id]
        lines = tuple(
            sorted(
                (
                    RepaymentLine(r.txn_id, by_id[r.txn_id].txn_date, r.amount_paise)
                    for r in mine
                    if r.txn_id in by_id
                ),
                key=lambda line: (line.txn_date, line.txn_id),
            )
        )
        repaid = sum(r.amount_paise for r in mine)
        outstanding = max(0, iou.owed_paise - repaid)
        confirmed = {r.txn_id for r in mine}
        suggestions = []
        if outstanding > 0:
            for credit in credits:
                key = f"repayment:{iou.id}:{credit.id}"
                unused = unused_paise(credit, repayments)
                if (
                    credit.txn_date >= debit.txn_date
                    and counterparty(credit) == person
                    and credit.id not in confirmed
                    and unused > 0
                    and key not in dismissed
                ):
                    suggestions.append(
                        Suggestion(
                            credit.id,
                            credit.txn_date,
                            credit.account,
                            credit.amount_paise,
                            unused,
                            key,
                        )
                    )
        suggestions.sort(key=lambda s: (s.txn_date, s.txn_id))
        result.append(
            IouStatus(
                iou=iou,
                lent_on=debit.txn_date,
                account=debit.account,
                counterparty=person,
                repaid_paise=repaid,
                outstanding_paise=outstanding,
                repayments=lines,
                suggestions=tuple(suggestions),
            )
        )
    result.sort(key=lambda s: (s.lent_on, s.iou.id), reverse=True)
    return result


def owed_total(statuses: Sequence[IouStatus]) -> int:
    return sum(s.outstanding_paise for s in statuses)


def _split(t: Txn, owed: int) -> list[Txn]:
    owed = min(owed, t.amount_paise)
    rows = [replace(t, amount_paise=owed, category=OWED_TO_ME)]
    if t.amount_paise > owed:
        rows.append(replace(t, amount_paise=t.amount_paise - owed))
    return rows


def apply_ious(
    txns: Sequence[Txn], ious: Sequence[Iou], repayments: Sequence[Repayment]
) -> list[Txn]:
    """The rows spending and the summary read: money owed to the owner, and money paid back,
    become 'owed_to_me' rows (neither spending nor income); the rest keeps its category."""
    owed_by_txn = {iou.txn_id: iou.owed_paise for iou in ious}
    repaid_by_txn: dict[int, int] = defaultdict(int)
    for r in repayments:
        repaid_by_txn[r.txn_id] += r.amount_paise
    result = []
    for t in txns:
        if t.direction == "debit" and t.id in owed_by_txn:
            result.extend(_split(t, owed_by_txn[t.id]))
        elif t.direction == "credit" and repaid_by_txn.get(t.id):
            result.extend(_split(t, repaid_by_txn[t.id]))
        else:
            result.append(t)
    return result
