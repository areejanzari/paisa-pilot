import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from paisa_pilot.cardbills.email import collapse
from paisa_pilot.cardbills.errors import Unreadable

# Longer wordings first, so "Payment Due Date" is matched whole, not as "Due Date".
LABELS: dict[str, tuple[str, ...]] = {
    "total": ("Total Amount Due", "Total Payment Due", "Total Dues"),
    "minimum": ("Minimum Amount Due", "Minimum Payment Due", "Minimum Due"),
    "due": ("Payment Due Date", "Due Date"),
    "statement": ("Statement Generation Date", "Statement Date", "Bill Date"),
}
GAP = 30  # most characters allowed between a label and its value
EARLIEST_DUE = timedelta(days=10)  # a due date may be this far before the email
LATEST_DUE = timedelta(days=60)  # ... or this far after it


@dataclass(frozen=True)
class Issuer:
    key: str
    name: str
    payee_match: str | None  # the word a payment to this card shows in a bank statement


# Only for naming a card and its default payment word, never for choosing how to read.
ISSUERS: dict[str, Issuer] = {
    i.key: i
    for i in (
        Issuer("hdfc", "HDFC Bank", "HDFC"),
        Issuer("sbi", "SBI Card", "SBI"),
        Issuer("icici", "ICICI Bank", "ICICI"),
        Issuer("axis", "Axis Bank", "AXIS"),
        Issuer("other", "Other bank", None),
    )
}


@dataclass(frozen=True)
class BillFigures:
    last4: str | None
    statement_date: date | None
    due_date: date
    total_paise: int
    minimum_paise: int | None


def _alternatives(words) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


_FIELD = {
    field: re.compile(rf"\b(?:{_alternatives(words)})\b", re.IGNORECASE)
    for field, words in LABELS.items()
}
_ANY_LABEL = re.compile(
    rf"\b(?:{_alternatives(w for words in LABELS.values() for w in words)})\b", re.IGNORECASE
)

AMOUNT = re.compile(
    r"(?:\b(?:Rs\.?|INR)|₹)\s*(?P<minus>-)?\s*(?P<num>\d(?:[\d,]*\d)?(?:\.\d{1,2})?)(?!\d)"
    r"(?:\s*(?P<cr>Cr|CR)\b)?"
)

MONTHS = {
    name: number
    for number, names in enumerate(
        [
            ("jan", "january"),
            ("feb", "february"),
            ("mar", "march"),
            ("apr", "april"),
            ("may",),
            ("jun", "june"),
            ("jul", "july"),
            ("aug", "august"),
            ("sep", "sept", "september"),
            ("oct", "october"),
            ("nov", "november"),
            ("dec", "december"),
        ],
        start=1,
    )
    for name in names
}
DATE = re.compile(
    r"\b(?P<d1>\d{1,2})[-/.](?P<m1>\d{1,2})[-/.](?P<y1>\d{4})\b"  # 05/12/2026, day first
    r"|\b(?P<d2>\d{1,2})[\s-]+(?P<mon2>[A-Za-z]{3,9})[\s,-]+(?P<y2>\d{4})\b"  # 22 Dec 2026
    r"|\b(?P<mon3>[A-Za-z]{3,9})\s+(?P<d3>\d{1,2}),?\s+(?P<y3>\d{4})\b"  # December 14, 2026
)
LAST4 = re.compile(
    r"\bending(?:\s+(?:in|with))?\s*[:\-]?\s*(\d{4})\b"
    r"|(?<![A-Za-z])(?:[Xx*]{2,}[\s-]*)+(\d{4})\b"
)


def _paise(match: re.Match[str]) -> int:
    if match["cr"] or match["minus"]:
        return 0  # a credit balance: nothing to pay
    return int(Decimal(match["num"].replace(",", "")) * 100)


def parse_amount(text: str) -> int | None:
    match = AMOUNT.search(text)
    return None if match is None else _paise(match)


def _date_of(match: re.Match[str]) -> date | None:
    try:
        if match["d1"]:
            return date(int(match["y1"]), int(match["m1"]), int(match["d1"]))
        day, month, year = (
            (match["d2"], match["mon2"], match["y2"])
            if match["d2"]
            else (match["d3"], match["mon3"], match["y3"])
        )
        number = MONTHS.get(month.lower())
        return None if number is None else date(int(year), number, int(day))
    except ValueError:  # 31/02/2026
        return None


def _first_date(text: str) -> tuple[int, date] | None:
    """Where the first real date in text starts, and the date."""
    for match in DATE.finditer(text):
        day = _date_of(match)
        if day is not None:
            return match.start(), day
    return None


def parse_date(text: str) -> date | None:
    found = _first_date(text)
    return None if found is None else found[1]


def find_last4(text: str) -> str | None:
    found = {a or b for a, b in LAST4.findall(text)}
    if len(found) > 1:
        raise Unreadable("conflicting_figures")
    return found.pop() if found else None


def _value_after(text: str, end: int, kind: str):
    """The value right after a label that ends at `end`, or None."""
    window = text[end : end + GAP + 40]
    if kind == "amount":
        match = AMOUNT.search(window)
        if match is None:
            return None
        start, value = match.start(), _paise(match)
    else:
        found = _first_date(window)
        if found is None:
            return None
        start, value = found
    gap = window[:start]
    if start > GAP or _ANY_LABEL.search(gap) or re.search(r"\d", gap):
        return None  # another label or number in between: a layout we don't read
    return value


def _field(text: str, field: str, kind: str):
    values = {
        value
        for label in _FIELD[field].finditer(text)
        if (value := _value_after(text, label.end(), kind)) is not None
    }
    if len(values) > 1:
        raise Unreadable("conflicting_figures")
    return values.pop() if values else None


def _header_row(text: str) -> bool:
    """Two labels with nothing but spaces or marks between them: a row of labels above a
    row of values. Which value belongs to which label is then a guess, so none is read."""
    previous = None
    for label in _ANY_LABEL.finditer(text):
        if previous is not None and not re.search(r"\w", text[previous : label.start()]):
            return True
        previous = label.end()
    return False


def read_figures(text: str, received_on: date) -> BillFigures:
    text = collapse(text)
    if _header_row(text):
        raise Unreadable("no_bill_figures")
    total = _field(text, "total", "amount")
    due = _field(text, "due", "date")
    if total is None or due is None:
        raise Unreadable("no_bill_figures")
    minimum = _field(text, "minimum", "amount")
    statement = _field(text, "statement", "date")
    last4 = find_last4(text)
    if total == 0:
        minimum = 0
    if minimum is not None and minimum > total:
        raise Unreadable("figures_dont_add_up")
    if not received_on - EARLIEST_DUE <= due <= received_on + LATEST_DUE:
        raise Unreadable("figures_dont_add_up")
    if statement is not None and statement > due:
        raise Unreadable("figures_dont_add_up")
    return BillFigures(last4, statement, due, total, minimum)
