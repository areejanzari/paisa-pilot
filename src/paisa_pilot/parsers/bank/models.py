from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import BaseModel, Field


class Direction(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class Transaction(BaseModel):
    txn_date: date
    value_date: date | None = None
    narration: str
    reference: str | None = None
    direction: Direction
    amount_paise: int = Field(gt=0)
    balance_paise: int | None = None


class StatementSummary(BaseModel):
    opening_balance_paise: int | None = None
    closing_balance_paise: int | None = None
    total_withdrawals_paise: int | None = None
    total_deposits_paise: int | None = None
    withdrawal_count: int | None = None
    deposit_count: int | None = None


def to_paise(text: str) -> int:
    """Convert an amount like '24,000.00' to integer paise (2400000)."""
    cleaned = text.replace(",", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"not an amount: {text!r}") from exc
    if value != value.quantize(Decimal("0.01")):
        raise ValueError(f"more than 2 decimal places: {text!r}")
    return int(value * 100)
