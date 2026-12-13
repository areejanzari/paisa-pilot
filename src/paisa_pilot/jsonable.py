"""Report dataclasses to JSON: 'x_paise' becomes 'x_rupees' as exact rupee text.

Shared by the API and the MCP servers, so both send the same shapes."""

from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from paisa_pilot.mcp.finance_server import rupees


def as_json(value: Any) -> Any:
    """Dataclasses to dicts. 'x_paise' becomes 'x_rupees' as exact rupee text, and
    'x_bps' becomes 'x_pct' as percent text (1050 -> '10.5')."""
    if is_dataclass(value) and not isinstance(value, type):
        result = {}
        for field in fields(value):
            item = getattr(value, field.name)
            if field.name.endswith("_paise"):
                result[field.name.removesuffix("_paise") + "_rupees"] = rupees(item)
            elif field.name.endswith("_bps"):
                result[field.name.removesuffix("_bps") + "_pct"] = percent(item)
            else:
                result[field.name] = as_json(item)
        return result
    if isinstance(value, list | tuple):
        return [as_json(item) for item in value]
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def percent(bps: int | None) -> str | None:
    return None if bps is None else f"{(Decimal(bps) / 100).normalize():f}"
