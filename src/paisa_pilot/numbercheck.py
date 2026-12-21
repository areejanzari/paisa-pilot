"""Checks that every number a model writes is one it was given.

Our code does all the maths; a model only quotes. So any number in its text (amounts with or
without a rupee sign, counts, days, dates, percentages) must appear in what it was shown.
"""

import re
from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

# Any run of digits not continuing another number: 'Rs.850', 'INR850' and '850' all give 850.
NUMBER = re.compile(r"(?<![\d,])(?<!\d\.)\d[\d,]*(?:\.\d+)?")
# Amounts written in words or shorthand ('twelve thousand', 'one lakh', '3k') can't be
# checked against the figures, so a text using them fails the check.
AMOUNT_WORDS = re.compile(
    r"\b(hundreds?|thousands?|lakhs?|lacs?|crores?|millions?|billions?)\b"
    r"|(?<![\w.])\d[\d,.]*\s?(k|l|cr|lac|lakh|mn|bn)\b",
    re.IGNORECASE,
)
UNVERIFIED = (
    "I couldn't check the figures in my answer against your data, so I didn't send it. "
    "Try asking again."
)


def numbers_in(text: str) -> set[Decimal]:
    """Every number in the text: '₹1,20,000' -> 120000, '38.5%' -> 38.5."""
    return {Decimal(match.replace(",", "")) for match in NUMBER.findall(text)}


# Dates are checked as dates, not as loose numbers: otherwise every date shown to the model
# (today's included) would make its year, month and day (1-31) "allowed" for any purpose.
ISO_DATE = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")
MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
)
ORDINAL = r"(?:st|nd|rd|th)?\b"
DAY_MONTH = re.compile(rf"\b(\d{{1,2}}){ORDINAL}\s+{MONTH}(?:,?\s+(\d{{4}})\b)?", re.I)
MONTH_DAY = re.compile(rf"\b{MONTH}\s+(\d{{1,2}}){ORDINAL}(?:,?\s+(\d{{4}})\b)?", re.I)
MONTH_YEAR = re.compile(rf"\b{MONTH}\s+(\d{{4}})\b", re.I)


def _month(word: str) -> int:
    names = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    return names.index(word[:3].lower()) + 1


def _source_dates(sources: Iterable[str]) -> tuple[list[str], set[date]]:
    """The sources with ISO dates blanked out, and the dates themselves."""
    dates: set[date] = set()
    blanked = []
    for source in sources:
        for y, m, d in ISO_DATE.findall(source):
            try:
                dates.add(date(int(y), int(m), int(d)))
            except ValueError:
                pass  # not a real date: its numbers stay loose numbers
        blanked.append(ISO_DATE.sub(lambda match: _blank_if_date(match), source))
    return blanked, dates


def _blank_if_date(match: re.Match[str]) -> str:
    try:
        date(int(match[1]), int(match[2]), int(match[3]))
    except ValueError:
        return match[0]
    return " "


def _with_rounding(found: set[Decimal]) -> set[Decimal]:
    return found | {n.quantize(Decimal(1), rounding=ROUND_HALF_UP) for n in found}


def allowed_numbers(sources: Iterable[str]) -> set[Decimal]:
    """Every number in the sources, plus each rounded half up to a whole number, so a
    whole-rupee '₹18,450' matches a tool's '18450.40'. Dates count only by their year;
    their month and day are matched as dates (see answer_problem)."""
    blanked, dates = _source_dates(sources)
    found: set[Decimal] = {Decimal(d.year) for d in dates}
    for source in blanked:
        found |= numbers_in(source)
    return _with_rounding(found)


def calculator_numbers(sources: Iterable[str]) -> set[Decimal]:
    """The numbers the calculator may take: allowed_numbers plus each negative figure with
    its sign ('-500.00' in a tool result allows -500.00). A hyphen inside a date or a word
    ('2026-12-13') is not a minus sign."""
    blanked, _ = _source_dates(sources)
    signed: set[Decimal] = set()
    for source in blanked:
        for match in NUMBER.finditer(source):
            start = match.start()
            before = source[start - 2] if start >= 2 else ""
            if start >= 1 and source[start - 1] == "-" and not before.isalnum():
                signed.add(-Decimal(match.group(0).replace(",", "")))
    return allowed_numbers(sources) | signed


def _bad_dates(
    answer: str, dates: set[date], matched: set[date] | None = None
) -> tuple[str, list[str]]:
    """The answer with its date mentions taken out, and those that match no date given.
    The given dates that a mention matched are added to `matched`."""
    bad: list[str] = []
    matched = set() if matched is None else matched

    def hits(test) -> bool:
        found = {x for x in dates if test(x)}
        matched.update(found)
        return bool(found)

    def check(match: re.Match[str], kind: str) -> str:
        text = match[0]
        if kind == "iso":
            y, m, d = int(match[1]), int(match[2]), int(match[3])
            ok = hits(lambda x: (x.year, x.month, x.day) == (y, m, d))
        elif kind == "month_year":
            m, y = _month(match[1]), int(match[2])
            # A whole month quotes no single date, so it adds nothing to `matched`.
            ok = any((x.year, x.month) == (y, m) for x in dates)
        else:
            if kind == "day_month":
                day, word, year = match[1], match[2], match[3]
            else:
                word, day, year = match[1], match[2], match[3]
            if word == "may":  # the word 'may', not the month
                return text
            m, d = _month(word), int(day)
            ok = hits(
                lambda x: (x.month, x.day) == (m, d) and (year is None or x.year == int(year))
            )
        if not ok:
            bad.append(text.strip())
        return " "

    answer = ISO_DATE.sub(lambda match: check(match, "iso"), answer)
    answer = DAY_MONTH.sub(lambda match: check(match, "day_month"), answer)
    answer = MONTH_DAY.sub(lambda match: check(match, "month_day"), answer)
    answer = MONTH_YEAR.sub(lambda match: check(match, "month_year"), answer)
    return answer, bad


def without_dates(text: str) -> str:
    """The text with its date mentions taken out, so '3 Dec' doesn't allow the number 3.
    Used for earlier answers, whose dates travel separately (see quoted_dates)."""
    return _bad_dates(text, set())[0]


def quoted_dates(answer: str, sources: Iterable[str]) -> tuple[date, ...]:
    """The source dates the answer's date mentions matched, sorted. Saved with a checked
    answer, so a later follow-up may quote the same dates."""
    _, dates = _source_dates(sources)
    matched: set[date] = set()
    _bad_dates(answer, dates, matched)
    return tuple(sorted(matched))


def answer_problem(answer: str, sources: Iterable[str]) -> str | None:
    """The correction note for the model, or None when every number checks out.

    A date in the answer ('14 Dec', 'Dec 14, 2026', 'November 2026', '2026-12-14') must be a
    date the sources hold; every other number must be a number they hold."""
    if not answer.strip():
        return "The reply was empty. Answer the question."
    words = sorted({m.group(0).strip() for m in AMOUNT_WORDS.finditer(answer)})
    if words:
        return (
            f"Amounts in words or shorthand are not allowed: {', '.join(words)}. "
            "Write each amount with ₹, copied from a tool result."
        )
    sources = list(sources)
    _, dates = _source_dates(sources)
    rest, bad_dates = _bad_dates(answer, dates)
    bad = bad_dates + [str(n) for n in sorted(numbers_in(rest) - allowed_numbers(sources))]
    if bad:
        return (
            f"These numbers are not in any tool result: {', '.join(bad)}. Copy numbers from "
            "the tools, or call a tool that gives them. Do not count or work out numbers "
            "yourself."
        )
    return None
