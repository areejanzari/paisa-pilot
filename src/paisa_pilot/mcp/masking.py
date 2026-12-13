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
    return LONG_NUMBER.sub(_keep_last_four, text)


def mask_value(value: Any) -> Any:
    """Mask every string inside nested lists and dicts; numbers and dates pass unchanged."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, list):
        return [mask_value(item) for item in value]
    if isinstance(value, dict):
        return {key: mask_value(item) for key, item in value.items()}
    return value
