import re
from dataclasses import dataclass
from datetime import date

from paisa_pilot.parsers.bank.columns import Column, ColumnKind, column_for, parse_amount
from paisa_pilot.parsers.bank.layout import Line, Word, parse_date
from paisa_pilot.parsers.bank.models import Direction, Transaction
from paisa_pilot.parsers.bank.roles import Roles, Row, balance_of, read_cells

MARKER_WORD = re.compile(r"^(Dr|Cr)\.?$", re.IGNORECASE)


@dataclass(frozen=True)
class Problem:
    row: int
    reason: str


@dataclass(frozen=True)
class BuildResult:
    transactions: list[Transaction]
    problems: list[Problem]


@dataclass(frozen=True)
class LineParts:
    txn_date: date
    value_date: date | None
    narration: list[Word]


def merge_markers(line: Line, max_gap: float = 6.0) -> Line:
    """Join a separate 'Dr'/'Cr' word onto the amount just before it.

    The merged word keeps the number's right edge, so a marker that only some rows
    have (like 'Dr' on an overdrawn balance) does not break column alignment.
    """
    words: list[Word] = []
    for word in line.words:
        previous = words[-1] if words else None
        if (
            previous is not None
            and MARKER_WORD.match(word.text)
            and word.x0 - previous.x1 <= max_gap
            and parse_amount(previous.text, strict=False) is not None
        ):
            words[-1] = Word(
                f"{previous.text} {word.text}",
                previous.x0,
                previous.x1,
                previous.top,
                previous.page,
            )
        else:
            words.append(word)
    return Line(page=line.page, top=line.top, words=words)


def leading_date(
    words: list[Word], max_position: int = 3, max_span: int = 3
) -> tuple[date, int] | None:
    """The first date near the start of a line, and the index just after it.

    Tries longer spans first, so a date split into words ('09', 'Dec', '2026') is read whole.
    """
    for start in range(min(max_position, len(words))):
        for span in range(max_span, 0, -1):
            chunk = words[start : start + span]
            if len(chunk) == span and (found := parse_date(" ".join(w.text for w in chunk))):
                return found, start + span
    return None


def split_line(line: Line, columns: list[Column], tolerance: float = 8.0) -> LineParts | None:
    """Separate a transaction line into its dates and its narration words."""
    first = leading_date(line.words)
    if first is None:
        return None
    txn_date, end = first
    rest = line.words[end:]

    value_date = None
    if second := leading_date(rest, max_position=1):
        value_date, used = second
        rest = rest[used:]

    date_columns = [c for c in columns if c.kind is ColumnKind.DATE]
    narration = []
    for word in rest:
        if column_for(word, columns) is not None:
            continue
        in_value_column = len(date_columns) > 1 and (
            date_columns[1].low - tolerance <= word.x0 <= date_columns[1].high + tolerance
        )
        if value_date is None and in_value_column and (found := parse_date(word.text)):
            value_date = found
            continue
        narration.append(word)
    return LineParts(txn_date, value_date, narration)


def _join(fragments: list[list[Word]], right_edges: dict[int, float], cut_slack: float) -> str:
    """Join wrapped narration lines.

    A line that runs right up to the narration's right edge on its page was cut mid-word,
    so the next line continues it with no space. Otherwise it wrapped at
    a space.
    """
    text = ""
    for i, words in enumerate(fragments):
        if not words:
            continue
        piece = " ".join(w.text for w in words)
        if text:
            previous = next(f for f in reversed(fragments[:i]) if f)
            last_word = previous[-1]
            cut = last_word.x1 >= right_edges[last_word.page] - cut_slack
            text += piece if cut else " " + piece
        else:
            text = piece
    return text


def collect_narrations(
    lines: list[Line],
    transaction_lines: list[Line],
    columns: list[Column],
    max_gap: float = 14.0,
    cut_slack: float = 4.0,
) -> list[str]:
    """Narration text for each transaction line, including the lines it wrapped onto.

    A wrapped line follows its transaction closely on the same page, holds no amounts,
    starts no further left than the narration does, and ends before the amount columns.
    """
    amount_left = min((c.low for c in columns if c.kind is ColumnKind.AMOUNT), default=0.0)
    position = {id(line): i for i, line in enumerate(transaction_lines)}
    fragments: list[list[list[Word]]] = [[] for _ in transaction_lines]
    current: int | None = None
    last: Line | None = None
    narration_left = 0.0

    for line in lines:
        if id(line) in position:
            current, last = position[id(line)], line
            parts = split_line(line, columns)
            words = parts.narration if parts else []
            fragments[current].append(words)
            narration_left = words[0].x0 if words else 0.0
            continue
        if current is None or last is None or not line.words:
            continue
        is_wrap = (
            line.page == last.page
            and line.top - last.top <= max_gap
            and all(column_for(w, columns) is None for w in line.words)
            and line.words[0].x0 >= narration_left - cut_slack
            and line.words[-1].x1 < amount_left
        )
        if is_wrap:
            fragments[current].append(line.words)
            last = line
        else:
            current = None

    right_edges: dict[int, float] = {}  # per page: layouts can differ between pages
    for frags in fragments:
        for f in frags:
            if f:
                page = f[-1].page
                right_edges[page] = max(right_edges.get(page, 0.0), f[-1].x1)
    return [_join(frags, right_edges, cut_slack) for frags in fragments]


def _size(row: Row, index: int | None) -> int:
    amount = row.get(index)
    return 0 if amount is None else abs(amount.paise)


def _direction_and_amount(
    row: Row, roles: Roles, previous_balance: int | None
) -> tuple[Direction, int] | str:
    """The direction and size of one row's movement, or the reason it can't be trusted."""
    balance = balance_of(row.get(roles.balance))
    if row.clashes:
        return "two values in one cell"

    if roles.amount is None:
        withdrawal, deposit = _size(row, roles.withdrawal), _size(row, roles.deposit)
        if withdrawal and deposit:
            return "both a withdrawal and a deposit"
        if not withdrawal and not deposit:
            return "no amount"
        if previous_balance is not None and balance is not None:
            expected = previous_balance - withdrawal + deposit
            if balance != expected:
                return f"balance is {balance}, expected {expected}"
        return (Direction.DEBIT, withdrawal) if withdrawal else (Direction.CREDIT, deposit)

    amount = row.get(roles.amount)
    if amount is None or amount.paise == 0:
        return "no amount"
    size = abs(amount.paise)

    from_marker = None
    if amount.paise < 0 or amount.marker == "dr":
        from_marker = Direction.DEBIT
    elif amount.marker == "cr":
        from_marker = Direction.CREDIT

    from_balance = None
    if previous_balance is not None and balance is not None:
        change = balance - previous_balance
        if abs(change) != size:
            return f"balance moved by {change}, but the amount is {size}"
        from_balance = Direction.DEBIT if change < 0 else Direction.CREDIT

    if from_marker and from_balance and from_marker is not from_balance:
        return f"marker says {from_marker}, balance says {from_balance}"
    direction = from_balance or from_marker
    if direction is None:
        return "direction unknown: no previous balance and no Dr/Cr marker"
    return direction, size


def build_transactions(
    lines: list[Line],
    transaction_lines: list[Line],
    columns: list[Column],
    roles: Roles,
    opening_balance_paise: int | None = None,
) -> BuildResult:
    """Turn transaction lines into Transactions, checking the balance on every row."""
    narrations = collect_narrations(lines, transaction_lines, columns)
    rows = read_cells(transaction_lines, columns)
    order = list(range(len(rows)))
    if roles.newest_first:
        order.reverse()

    transactions: list[Transaction] = []
    problems: list[Problem] = []
    previous_balance = opening_balance_paise
    for i in order:
        parts = split_line(transaction_lines[i], columns)
        outcome = _direction_and_amount(rows[i], roles, previous_balance)
        balance = balance_of(rows[i].get(roles.balance))

        # Deliberate: resync to the bank's printed balance after every row, so one bad
        # row is reported once instead of making every later row fail too. The totals
        # check over the whole statement still catches anything a resync could hide.
        if balance is not None:
            previous_balance = balance
        elif previous_balance is not None and not isinstance(outcome, str):
            direction, amount = outcome  # no balance printed: carry the expected one
            previous_balance += -amount if direction is Direction.DEBIT else amount
        else:
            previous_balance = None  # unknown after an unreadable row with no balance

        if parts is None:
            problems.append(Problem(i, "no date"))
            continue
        if isinstance(outcome, str):
            problems.append(Problem(i, outcome))
            continue
        direction, amount = outcome
        transactions.append(
            Transaction(
                txn_date=parts.txn_date,
                value_date=parts.value_date,
                narration=narrations[i],
                direction=direction,
                amount_paise=amount,
                balance_paise=balance,
            )
        )
    return BuildResult(transactions, problems)
