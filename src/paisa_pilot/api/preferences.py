"""Settings and monthly budgets."""

import re
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel

from paisa_pilot.api.deps import ConnDep
from paisa_pilot.categoriser import Category
from paisa_pilot.mcp.finance_server import rupees
from paisa_pilot.storage import preferences
from paisa_pilot.storage.preferences import UserSettings

router = APIRouter()

RUPEES = re.compile(r"^\d+(\.\d{1,2})?$")


def paise_from_rupees(text: str) -> int:
    """'8000.5' to 800050, exactly. Decimal, not float, so no paise are lost."""
    text = text.strip()
    if not RUPEES.match(text):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "use rupees like 8000 or 8000.50"
        )
    return int(Decimal(text) * 100)


class BudgetIn(BaseModel):
    monthly_limit_rupees: str


@router.get("/settings")
def get_settings(conn: ConnDep) -> UserSettings:
    return preferences.load_settings(conn)


@router.put("/settings")
def put_settings(body: UserSettings, conn: ConnDep) -> UserSettings:
    preferences.save_settings(conn, body)
    return body


@router.get("/budgets")
def get_budgets(conn: ConnDep) -> dict[str, str]:
    return {c.value: rupees(p) for c, p in preferences.list_budgets(conn).items()}


@router.put("/budgets/{category}")
def put_budget(category: Category, body: BudgetIn, conn: ConnDep) -> dict[str, str]:
    limit = paise_from_rupees(body.monthly_limit_rupees)
    if limit <= 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "a budget must be more than zero"
        )
    preferences.set_budget(conn, category, limit)
    return {category.value: rupees(limit)}


@router.delete("/budgets/{category}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(category: Category, conn: ConnDep) -> Response:
    if not preferences.remove_budget(conn, category):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no budget for {category.value}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
