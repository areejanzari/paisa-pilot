"""Hiding personal identifiers in text before it reaches a model."""

import re
from typing import Any

# A UPI ID or email: keep the first two characters and the provider, so a model can
# still tell 'sw***@icici' (a merchant) from 'ra***@okaxis' (a person).
HANDLE = re.compile(r"\b([\w.\-]{1,2})[\w.\-]*@([a-zA-Z][\w.\-]*)")
# A card number written in groups of four: 4111 1111 1111 1111 or 4111-1111-1111-1111.
SPACED_CARD = re.compile(r"(?<![\d.])\d{4}(?:[ -]\d{4}){3}(?![\d.])")
# A mobile number written with a space or dash: 98765 43210, 987-654-3210.
SPACED_PHONE = re.compile(
    r"(?<![\d.])(?:[6-9]\d{4}[ -]\d{5}|[6-9]\d{2}[ -]\d{3}[ -]\d{4})(?![\d.])"
)
# An Indian mobile number: 10 digits starting 6-9.
PHONE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
# Account, card or reference numbers: 9+ digits. Not part of an amount like 123456789.00.
LONG_NUMBER = re.compile(r"(?<![\d.])\d{9,}(?![\d.])")


# Digits with at most one space or dash between any two: a phone or card number in any
# grouping ('9 8 7 65 4321', Amex '3782 822463 10005'). Masked only when the digit count
# fits one (see _grouped), so dates and short amounts stay.
GROUPED = re.compile(r"(?<![\d.,])\d(?:[ -]?\d){9,18}(?![\d.])")
# Nine or more single digits split by commas: '9,8,7,6,5,4,3,2,1,0'.
# A list in brackets ('[1, 2, ... 9]', from a tool result) is left alone.
COMMA_DIGITS = re.compile(r"(?<![\d,\[])\d(?:\s*,\s*\d){8,}(?!\d|\s*\])")
# A date ('2026-12-19' or '20261219') is never part of a phone or card number.
DATE = re.compile(
    r"(?<!\d)((?:19|20)\d\d-\d\d-\d\d|(?:19|20)\d\d(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01]))(?!\d)"
)
# Six or more digits spoken as words: 'nine eight seven six five four ...'.
DIGIT_WORD = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|oh)"
SPOKEN = re.compile(rf"\b{DIGIT_WORD}(?:[\s,-]+{DIGIT_WORD}\b){{5,}}", re.IGNORECASE)


def _grouped(match: re.Match[str]) -> str:
    if DATE.search(match.group(0)):  # keep the date; mask only what is around it
        pieces = DATE.split(match.group(0))
        return "".join(p if i % 2 else GROUPED.sub(_grouped, p) for i, p in enumerate(pieces))
    digits = re.sub(r"\D", "", match.group(0))
    phone = len(digits) == 10 and digits[0] in "6789"
    with_code = len(digits) == 12 and digits.startswith("91") and digits[2] in "6789"
    card = 13 <= len(digits) <= 19
    return _keep_last_four_digits(match) if phone or with_code or card else match.group(0)


def _spoken(match: re.Match[str]) -> str:
    text = match.group(0)
    words = list(re.finditer(DIGIT_WORD, text, re.IGNORECASE))
    for word in reversed(words[:-4]):
        text = text[: word.start()] + "XXXX" + text[word.end() :]
    return text


def _keep_last_four(match: re.Match[str]) -> str:
    digits = match.group(0)
    return "X" * (len(digits) - 4) + digits[-4:]


def _keep_last_four_digits(match: re.Match[str]) -> str:
    """Hide every digit but the last four, keeping spaces and dashes where they were."""
    text = match.group(0)
    hide = sum(c.isdigit() for c in text) - 4
    out = []
    for c in text:
        if c.isdigit() and hide > 0:
            out.append("X")
            hide -= 1
        else:
            out.append(c)
    return "".join(out)


def mask_text(text: str) -> str:
    """Mask UPI IDs, emails, phone numbers and long account-like numbers in one string."""
    text = HANDLE.sub(r"\1***@\2", text)
    text = SPACED_CARD.sub(_keep_last_four_digits, text)
    text = SPACED_PHONE.sub(_keep_last_four_digits, text)
    text = PHONE.sub(_keep_last_four, text)
    text = LONG_NUMBER.sub(_keep_last_four, text)
    text = GROUPED.sub(_grouped, text)
    text = COMMA_DIGITS.sub(_keep_last_four_digits, text)
    return SPOKEN.sub(_spoken, text)


def mask_value(value: Any) -> Any:
    """Mask every string inside nested lists and dicts; numbers and dates pass unchanged."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, list):
        return [mask_value(item) for item in value]
    if isinstance(value, dict):
        return {key: mask_value(item) for key, item in value.items()}
    return value
