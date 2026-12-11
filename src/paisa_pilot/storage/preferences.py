"""The user's settings and monthly budgets per category."""

import argparse

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Connection, delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.categoriser import Category
from paisa_pilot.importer import account_label
from paisa_pilot.storage.schema import budgets, settings

DEFAULT_ESSENTIALS = [
    Category.GROCERIES,
    Category.RENT,
    Category.BILLS,
    Category.EMI,
    Category.HEALTH,
    Category.INSURANCE,
    Category.FUEL,
    Category.EDUCATION,
]


class UserSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    liquid_accounts: list[str] = []  # empty means every account
    essential_categories: list[Category] = Field(default_factory=lambda: list(DEFAULT_ESSENTIALS))
    nudge_categories: list[Category] = []
    nudge_threshold_pct: int = Field(25, ge=1, le=500)
    salary_day: int | None = Field(None, ge=1, le=31)
    emergency_target_months: int = Field(6, ge=1, le=36)
    small_purchase_limit_paise: int = Field(50_000, gt=0)
    small_leak_share_pct: int = Field(10, ge=1, le=100)
    stale_data_days: int = Field(10, ge=1, le=90)
    count_card_payments: bool = True

    @field_validator("liquid_accounts")
    @classmethod
    def same_labels_as_import(cls, labels: list[str]) -> list[str]:
        """'Jio-Savings' becomes 'jio-savings', the label the import stored."""
        try:
            return [account_label(label) for label in labels]
        except argparse.ArgumentTypeError as error:
            raise ValueError(str(error)) from error


def load_settings(conn: Connection) -> UserSettings:
    data = conn.execute(select(settings.c.data).where(settings.c.id == 1)).scalar()
    return UserSettings() if data is None else UserSettings.model_validate(data)


def save_settings(conn: Connection, user_settings: UserSettings) -> None:
    data = user_settings.model_dump(mode="json")
    conn.execute(
        pg_insert(settings)
        .values(id=1, data=data)
        .on_conflict_do_update(index_elements=["id"], set_={"data": data, "updated_at": func.now()})
    )


def list_budgets(conn: Connection) -> dict[Category, int]:
    rows = conn.execute(select(budgets.c.category, budgets.c.monthly_limit_paise))
    return {Category(r.category): r.monthly_limit_paise for r in rows}


def set_budget(conn: Connection, category: Category, limit_paise: int) -> None:
    if limit_paise <= 0:
        raise ValueError("a budget must be more than zero")
    conn.execute(
        pg_insert(budgets)
        .values(category=category.value, monthly_limit_paise=limit_paise)
        .on_conflict_do_update(
            index_elements=["category"], set_={"monthly_limit_paise": limit_paise}
        )
    )


def remove_budget(conn: Connection, category: Category) -> bool:
    removed = conn.execute(delete(budgets).where(budgets.c.category == category.value))
    return removed.rowcount > 0
