import re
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
    "withdrawal_count": ("dr count", "debit count", "no of debits", "no of withdrawals"),
    "deposit_count": ("cr count", "credit count", "no of credits", "no of deposits"),
}
COUNT_FIELDS = {"withdrawal_count", "deposit_count"}
BALANCE_FIELDS = {"opening_balance_paise", "closing_balance_paise"}

# Whole-label lookup, for header cells stacked over two lines (see stack_cells).
PHRASES = {label: field_name for field_name, labels in LABELS.items() for label in labels}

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


def _phrase(text: str) -> str:
    """'NO.OF  WITHDRAWALS:' -> 'no of withdrawals'."""
    return " ".join(re.findall(r"[a-z]+", text.lower()))


def stack_cells(upper: Line, lower: Line) -> list[Word]:
    """Header cells printed over two lines, joined into one cell per column.

    Each upper word joins the lower words it overlaps horizontally, so 'OPENING' over
    'BALANCE' becomes the cell 'OPENING BALANCE'. Only cells with words from both lines
    are returned: a word that merely sits on one of the lines is not a stacked label.
    """
    used: set[int] = set()
    cells = []
    for top_word in upper.words:
        parts = [top_word]
        for k, word in enumerate(lower.words):
            if k not in used and word.x0 < top_word.x1 and top_word.x0 < word.x1:
                parts.append(word)
                used.add(k)
        if len(parts) > 1:
            cells.append(
                Word(
                    " ".join(w.text for w in parts),
                    min(w.x0 for w in parts),
                    max(w.x1 for w in parts),
                    upper.top,
                    upper.page,
                )
            )
    return cells


def _stacked_labels(upper: Line, lower: Line) -> list[tuple[str, float]]:
    """(field, centre) for every header cell that is a whole summary label."""
    found = []
    for cell in stack_cells(upper, lower):
        if field_name := PHRASES.get(_phrase(cell.text)):
            found.append((field_name, (cell.x0 + cell.x1) / 2))
    return found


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
    stack_gap: float = 14.0,
) -> SummaryRead:
    """Read the opening and closing balance, totals and counts printed on the statement."""
    is_transaction = {id(line) for line in transaction_lines}
    found: dict[str, set[int]] = {}
    skip: set[int] = set()

    def record(field_name: str, value: int | None) -> None:
        if value is not None:
            found.setdefault(field_name, set()).add(value)

    for index, line in enumerate(lines):
        if id(line) in is_transaction or index in skip:
            continue
        # Lines below this one, up to the next transaction line: values never come from
        # inside the transaction table.
        following = list(takewhile(lambda x: id(x) not in is_transaction, lines[index + 1 :]))
        matches = find_labels(line)

        # A header printed over two lines ('OPENING' over 'BALANCE') reads better as
        # stacked cells. Use that reading only when it finds more labels than this line alone.
        below = following[0] if following else None
        if below is not None and below.page == line.page and below.top - line.top <= stack_gap:
            stacked = _stacked_labels(line, below)
            if len(stacked) > len(matches):
                skip.add(index + 1)
                for field_name, center in stacked:
                    # The label ends on the lower line, so measure the gap from there.
                    value = _value_below(
                        field_name, center, below, following[1:], max_gap, max_distance
                    )
                    record(field_name, value)
                continue

        for i, match in enumerate(matches):
            stop = matches[i + 1].start if i + 1 < len(matches) else len(line.words)
            value = _value_beside(match.field_name, line, match.end, stop)
            if value is None:
                value = _value_below(
                    match.field_name, match.center, line, following, max_gap, max_distance
                )
            record(match.field_name, value)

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
