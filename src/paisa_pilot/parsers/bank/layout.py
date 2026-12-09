import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import median

DATE_FORMATS = ("%d-%b-%Y", "%d-%B-%Y", "%d-%m-%Y", "%d-%b-%y", "%d-%m-%y", "%d %b %Y")
_SPACED_SEPARATOR = re.compile(r"\s*([-/.])\s*")
_OTHER_SEPARATOR = re.compile(r"[/.]")


@dataclass(frozen=True)
class Word:
    text: str
    x0: float
    x1: float
    top: float
    page: int


@dataclass
class Line:
    page: int
    top: float
    words: list[Word] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


def normalize_date_text(text: str) -> str:
    """'09 - Dec-2026' -> '09-Dec-2026'; '09/12/ 2026' -> '09-12-2026'."""
    text = _SPACED_SEPARATOR.sub(r"\1", text.strip())
    return _OTHER_SEPARATOR.sub("-", text)


def parse_date(text: str) -> date | None:
    """Return the date if text matches a known statement date format, else None."""
    cleaned = normalize_date_text(text)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def group_lines(words: list[Word], tolerance: float = 3.0) -> list[Line]:
    """Group words that sit at the same height on the same page into lines."""
    lines: list[Line] = []
    for word in sorted(words, key=lambda w: (w.page, w.top, w.x0)):
        last = lines[-1] if lines else None
        if last and last.page == word.page and abs(last.top - word.top) <= tolerance:
            last.words.append(word)
        else:
            lines.append(Line(page=word.page, top=word.top, words=[word]))
    for line in lines:
        line.words.sort(key=lambda w: w.x0)
    return lines


def find_date(line: Line, max_position: int = 3) -> tuple[int, date] | None:
    """Find a date among the first few words, allowing it to span up to 3 words."""
    for i in range(min(max_position, len(line.words))):
        for span in (1, 2, 3):
            chunk = line.words[i : i + span]
            if len(chunk) < span:
                break
            found = parse_date(" ".join(w.text for w in chunk))
            if found:
                return i, found
    return None


def find_transaction_lines(
    lines: list[Line],
    period: tuple[date, date] | None = None,
    tolerance: float = 5.0,
    slack_days: int = 5,
) -> list[Line]:
    """Lines whose date sits in the date column and, if known, within the statement period."""
    candidates = [(line, hit) for line in lines if (hit := find_date(line))]
    if period:
        start, end = period[0] - timedelta(days=slack_days), period[1] + timedelta(days=slack_days)
        candidates = [(line, (i, d)) for line, (i, d) in candidates if start <= d <= end]
    if not candidates:
        return []
    date_x = median(line.words[i].x0 for line, (i, _) in candidates)
    return [line for line, (i, _) in candidates if abs(line.words[i].x0 - date_x) <= tolerance]
