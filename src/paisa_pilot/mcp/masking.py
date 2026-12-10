"""Hiding personal identifiers in text before it reaches a model."""

import re
from typing import Any

# A UPI ID or email: keep the first two characters and the provider, so a model can
# still tell 'sw***@icici' (a merchant) from 'ra***@okaxis' (a person).
HANDLE = re.compile(r"\b([\w.\-]{1,2})[\w.\-]*@([a-zA-Z][\w.\-]*)")
# An Indian mobile number: 10 digits starting 6-9.
PHONE = re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)")
# Account, card or reference numbers: 9+ digits. Not part of an amount like 123456789.00.
LONG_NUMBER = re.compile(r"(?<![\d.])\d{9,}(?![\d.])")


def _keep_last_four(match: re.Match[str]) -> str:
    digits = match.group(0)
    return "X" * (len(digits) - 4) + digits[-4:]


def mask_text(text: str) -> str:
    """Mask UPI IDs, emails, phone numbers and long account-like numbers in one string."""
    text = HANDLE.sub(r"\1***@\2", text)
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
