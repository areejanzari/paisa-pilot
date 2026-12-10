import re
from dataclasses import dataclass
from enum import StrEnum

from paisa_pilot.parsers.bank.layout import Line, Word, parse_date
from paisa_pilot.parsers.bank.models import to_paise

CURRENCY_PREFIX = re.compile(r"^(₹|Rs\.?|INR)\s*", re.IGNORECASE)
DR_CR_SUFFIX = re.compile(r"\s*(Dr|Cr)\.?$", re.IGNORECASE)
NUMBER = re.compile(r"^\(?-?[\d,]*\d(\.\d{1,2})?\)?$")


class ColumnKind(StrEnum):
    DATE = "date"
    AMOUNT = "amount"


@dataclass(frozen=True)
class Amount:
    paise: int
    marker: str | None = None


@dataclass(frozen=True)
class Column:
    kind: ColumnKind
    low: float
    high: float
    support: int


def parse_amount(text: str, strict: bool = True) -> Amount | None:
    """Read an amount like '₹1,200.00', '(500.00)' or '500.00 Dr'.

    strict=True accepts only text that clearly looks like money: decimals,
    comma grouping, a currency symbol or a Dr/Cr marker. strict=False also
    accepts a bare number like '500', for use once a column is known to hold money.
    """
    raw = text.strip()
    has_currency = bool(CURRENCY_PREFIX.match(raw))
    raw = CURRENCY_PREFIX.sub("", raw)

    marker = None
    if match := DR_CR_SUFFIX.search(raw):
        marker = match.group(1).lower()
        raw = raw[: match.start()]

    if not NUMBER.match(raw):
        return None
    negative = raw.startswith("-") or (raw.startswith("(") and raw.endswith(")"))
    digits = raw.strip("()-")

    looks_like_money = "." in digits or "," in digits or has_currency or marker is not None
    if strict and not looks_like_money:
        return None

    paise = to_paise(digits)
    return Amount(paise=-paise if negative else paise, marker=marker)


def cluster(points: list[tuple[float, int]], gap: float) -> list[list[tuple[float, int]]]:
    """Group (edge, line_index) points wherever neighbouring edges are more than `gap` apart."""
    groups: list[list[tuple[float, int]]] = []
    for point in sorted(points):
        if groups and point[0] - groups[-1][-1][0] <= gap:
            groups[-1].append(point)
        else:
            groups.append([point])
    return groups


def find_columns(
    transaction_lines: list[Line], gap: float = 8.0, min_share: float = 0.6
) -> list[Column]:
    """Find date and amount columns from how values line up across transaction rows."""
    date_points: list[tuple[float, int]] = []
    amount_points: list[tuple[float, int]] = []
    for index, line in enumerate(transaction_lines):
        for word in line.words:
            if parse_amount(word.text, strict=True):
                amount_points.append((word.x1, index))
            elif parse_date(word.text):
                date_points.append((word.x0, index))

    min_support = {ColumnKind.DATE: min_share * len(transaction_lines), ColumnKind.AMOUNT: 1}
    columns = []
    for kind, points in ((ColumnKind.DATE, date_points), (ColumnKind.AMOUNT, amount_points)):
        for group in cluster(points, gap):
            edges = [edge for edge, _ in group]
            rows = {line_index for _, line_index in group}
            if len(rows) >= min_support[kind]:
                columns.append(Column(kind, low=min(edges), high=max(edges), support=len(rows)))
    return sorted(columns, key=lambda c: c.low)


def column_for(word: Word, columns: list[Column], tolerance: float = 8.0) -> int | None:
    """Index of the amount column this word sits in, matched by its right edge."""
    if parse_amount(word.text, strict=False) is None:
        return None
    for index, column in enumerate(columns):
        in_range = column.low - tolerance <= word.x1 <= column.high + tolerance
        if column.kind is ColumnKind.AMOUNT and in_range:
            return index
    return None
