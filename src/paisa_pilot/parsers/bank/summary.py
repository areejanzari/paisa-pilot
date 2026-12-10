from dataclasses import dataclass, field
from datetime import date
from itertools import takewhile

from paisa_pilot.parsers.bank.columns import parse_amount
from paisa_pilot.parsers.bank.layout import Line, Word, parse_date
from paisa_pilot.parsers.bank.models import StatementSummary
from paisa_pilot.parsers.bank.roles import balance_of
from paisa_pilot.parsers.bank.rows import leading_date

# Summary labels vary far less between banks than table headers do, and everything
# read here is only used to cross-check the transactions, never to build them.
LABELS: dict[str, tuple[str, ...]] = {
    "opening_balance_paise": ("opening balance", "opening bal"),
    "closing_balance_paise": ("closing balance", "closing bal"),
    "total_withdrawals_paise": ("total withdrawals", "total debits", "withdrawals", "debits"),
    "total_deposits_paise": ("total deposits", "total credits", "deposits", "credits"),
    "withdrawal_count": ("dr count", "debit count", "no of debits"),
    "deposit_count": ("cr count", "credit count", "no of credits"),
}
COUNT_FIELDS = {"withdrawal_count", "deposit_count"}
BALANCE_FIELDS = {"opening_balance_paise", "closing_balance_paise"}

# Longest labels first, so "total debits" is matched before "debits" can be.
_ORDERED = sorted(
    ((field_name, label.split()) for field_name, labels in LABELS.items() for label in labels),
    key=lambda item: -len(item[1]),
)


@dataclass(frozen=True)
class LabelMatch:
    field_name: str
    start: int  # index of the label's first word in the line
    end: int  # index just after the label's last word
    center: float


@dataclass
class SummaryRead:
    summary: StatementSummary
    conflicts: list[str] = field(default_factory=list)  # fields seen with different values


def _token(text: str) -> str:
    return text.lower().strip(":.-()")


def find_labels(line: Line) -> list[LabelMatch]:
    """Summary labels on a line, never letting two labels share a word."""
    tokens = [_token(w.text) for w in line.words]
    used: set[int] = set()
    matches = []
    for field_name, label in _ORDERED:
        size = len(label)
        for start in range(len(tokens) - size + 1):
            span = range(start, start + size)
            if tokens[start : start + size] == label and not used.intersection(span):
                used.update(span)
                words = line.words[start : start + size]
                center = (words[0].x0 + words[-1].x1) / 2
                matches.append(LabelMatch(field_name, start, start + size, center))
    return sorted(matches, key=lambda m: m.start)


def _value(field_name: str, word: Word) -> int | None:
    if field_name in COUNT_FIELDS:
        return int(word.text) if word.text.isdigit() else None
    amount = parse_amount(word.text, strict=False)
    if amount is None:
        return None
    return balance_of(amount) if field_name in BALANCE_FIELDS else abs(amount.paise)


def _value_beside(field_name: str, line: Line, start: int, stop: int) -> int | None:
    """The first value between a label and the next label on the same line."""
    for word in line.words[start:stop]:
        if (value := _value(field_name, word)) is not None:
            return value
    return None


def _closest_value(field_name: str, center: float, line: Line, max_distance: float) -> int | None:
    """The value on `line` whose centre is nearest to `center`, within max_distance."""
    best: tuple[float, int] | None = None
    for word in line.words:
        value = _value(field_name, word)
        distance = abs((word.x0 + word.x1) / 2 - center)
        if value is not None and distance <= max_distance and (best is None or distance < best[0]):
            best = (distance, value)
    return best[1] if best else None


def _value_below(
    field_name: str,
    center: float,
    label_line: Line,
    following: list[Line],
    max_gap: float,
    max_distance: float,
) -> int | None:
    """The value under a label, for summaries laid out as a header row over a value row.

    Looks down through the following lines and takes the first one with a value under the
    label, so an unrelated line in between doesn't hide it. Stops at another page or once
    the lines are more than max_gap below the label.
    """
    for below in following:
        if below.page != label_line.page or below.top - label_line.top > max_gap:
            return None
        if (value := _closest_value(field_name, center, below, max_distance)) is not None:
            return value
    return None


def read_summary(
    lines: list[Line],
    transaction_lines: list[Line],
    max_gap: float = 30.0,
    max_distance: float = 40.0,
) -> SummaryRead:
    """Read the opening and closing balance, totals and counts printed on the statement."""
    is_transaction = {id(line) for line in transaction_lines}
    found: dict[str, set[int]] = {}

    for index, line in enumerate(lines):
        if id(line) in is_transaction:
            continue
        # Lines below this one, up to the next transaction line: values never come from
        # inside the transaction table.
        following = list(takewhile(lambda x: id(x) not in is_transaction, lines[index + 1 :]))
        matches = find_labels(line)
        for i, match in enumerate(matches):
            stop = matches[i + 1].start if i + 1 < len(matches) else len(line.words)
            value = _value_beside(match.field_name, line, match.end, stop)
            if value is None:
                value = _value_below(
                    match.field_name, match.center, line, following, max_gap, max_distance
                )
            if value is not None:
                found.setdefault(match.field_name, set()).add(value)

    values = {name: next(iter(seen)) for name, seen in found.items() if len(seen) == 1}
    conflicts = sorted(name for name, seen in found.items() if len(seen) > 1)
    return SummaryRead(StatementSummary(**values), conflicts)


@dataclass
class PeriodRead:
    period: tuple[date, date] | None
    candidates: list[tuple[date, date]] = field(default_factory=list)  # every range seen


def read_period(lines: list[Line]) -> PeriodRead:
    """The statement period, from text like '01-Nov-2026 to 30-Nov-2026'.

    The same range printed on every page is fine. Two different ranges are reported
    instead of picking one, and the period is left empty.
    """
    seen: list[tuple[date, date]] = []
    for line in lines:
        words = line.words
        for k, word in enumerate(words):
            if _token(word.text) != "to":
                continue
            after = leading_date(words[k + 1 :], max_position=1)
            start = None
            for span in (3, 2, 1):
                if k - span >= 0 and (
                    found := parse_date(" ".join(w.text for w in words[k - span : k]))
                ):
                    start = found
                    break
            if start is not None and after is not None and start <= after[0]:
                if (start, after[0]) not in seen:
                    seen.append((start, after[0]))
    period = seen[0] if len(seen) == 1 else None
    return PeriodRead(period, seen)
