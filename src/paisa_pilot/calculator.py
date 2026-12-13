from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

OPS = ("add", "subtract", "multiply", "divide", "percent_of", "percent_change")
MAX_INPUTS = 20
CENTS = Decimal("0.01")


class CalcError(Exception):
    """Shown to the model, so it can correct the call."""


@dataclass(frozen=True)
class Calculation:
    op: str
    inputs: tuple[str, ...]
    result: str
    text: str  # the sum written out, e.g. '6800 − 5100 = 1700.00'


def _read(raw: str) -> tuple[str, Decimal]:
    cleaned = raw.replace(",", "").replace("₹", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise CalcError(f"not a number: {raw}") from None
    if not value.is_finite():
        raise CalcError(f"not a number: {raw}")
    return cleaned, value


def _divide(a: Decimal, b: Decimal) -> Decimal:
    if b == 0:
        raise CalcError("cannot divide by zero")
    return a / b


def calculate(op: str, numbers: Sequence[str], allowed: set[Decimal]) -> Calculation:
    if op not in OPS:
        raise CalcError(f"op must be one of {', '.join(OPS)}")
    low, high = (2, MAX_INPUTS) if op in ("add", "multiply") else (2, 2)
    if not low <= len(numbers) <= high:
        wanted = f"{low} to {high}" if low != high else str(low)
        raise CalcError(f"{op} takes {wanted} numbers")

    read = [_read(str(raw)) for raw in numbers]
    unknown = [shown for shown, value in read if value not in allowed]
    if unknown:
        raise CalcError(
            f"not in any tool result of this question: {', '.join(unknown)}; "
            "call a tool that gives them"
        )
    shown = [s for s, _ in read]
    values = [v for _, v in read]

    if op == "add":
        result, text = sum(values, Decimal(0)), " + ".join(shown)
    elif op == "subtract":
        result, text = values[0] - values[1], f"{shown[0]} − {shown[1]}"
    elif op == "multiply":
        result = Decimal(1)
        for value in values:
            result *= value
        text = " × ".join(shown)
    elif op == "divide":
        result, text = _divide(values[0], values[1]), f"{shown[0]} ÷ {shown[1]}"
    elif op == "percent_of":
        result = _divide(values[0], values[1]) * 100
        text = f"{shown[0]} as % of {shown[1]}"
    else:  # percent_change
        result = _divide(values[1] - values[0], values[0]) * 100
        text = f"% change from {shown[0]} to {shown[1]}"

    try:
        rounded = f"{result.quantize(CENTS, rounding=ROUND_HALF_UP):f}"
    except InvalidOperation:  # more digits than Decimal keeps exactly
        raise CalcError("the result is too large") from None
    return Calculation(op, tuple(shown), rounded, f"{text} = {rounded}")
