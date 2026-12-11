from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy import delete

from paisa_pilot.categoriser import Category
from paisa_pilot.storage.preferences import (
    UserSettings,
    list_budgets,
    load_settings,
    remove_budget,
    save_settings,
    set_budget,
)
from paisa_pilot.storage.schema import budgets, settings

# --- No database needed ---


def test_defaults_match_the_spec():
    s = UserSettings()

    assert s.liquid_accounts == []
    assert s.nudge_categories == []
    assert s.salary_day is None
    assert (
        s.nudge_threshold_pct,
        s.emergency_target_months,
        s.small_purchase_limit_paise,
        s.small_leak_share_pct,
        s.stale_data_days,
        s.count_card_payments,
    ) == (25, 6, 50_000, 10, 10, True)
    assert set(s.essential_categories) == {
        Category.GROCERIES,
        Category.RENT,
        Category.BILLS,
        Category.EMI,
        Category.HEALTH,
        Category.INSURANCE,
        Category.FUEL,
        Category.EDUCATION,
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("salary_day", 0),
        ("salary_day", 32),
        ("essential_categories", ["pizza"]),
        ("nudge_threshold_pct", 0),
        ("emergency_target_months", 37),
        ("small_purchase_limit_paise", 0),
        ("small_leak_share_pct", 101),
        ("stale_data_days", 91),
        ("surprise", 1),
    ],
)
def test_bad_settings_are_refused(field, value):
    with pytest.raises(ValidationError):
        UserSettings(**{field: value})


def test_liquid_account_labels_are_normalised():
    assert UserSettings(liquid_accounts=["  Jio-Savings "]).liquid_accounts == ["jio-savings"]


def test_bad_liquid_account_label_is_refused():
    with pytest.raises(ValidationError):
        UserSettings(liquid_accounts=["my account"])


@pytest.mark.parametrize("limit", [0, -100])
def test_zero_or_negative_budget_is_refused(limit):
    conn = MagicMock()

    with pytest.raises(ValueError):
        set_budget(conn, Category.FOOD, limit)
    conn.execute.assert_not_called()


# --- Against Postgres ---


@pytest.mark.integration
def test_settings_are_defaults_until_saved(conn):
    conn.execute(delete(settings))

    assert load_settings(conn) == UserSettings()


@pytest.mark.integration
def test_settings_round_trip(conn):
    conn.execute(delete(settings))
    saved = UserSettings(salary_day=1, liquid_accounts=["jio-savings"])

    save_settings(conn, saved)
    save_settings(conn, saved.model_copy(update={"stale_data_days": 20}))

    loaded = load_settings(conn)
    assert (loaded.salary_day, loaded.liquid_accounts, loaded.stale_data_days) == (
        1,
        ["jio-savings"],
        20,
    )


@pytest.mark.integration
def test_budgets_set_replace_and_remove(conn):
    conn.execute(delete(budgets))

    set_budget(conn, Category.FOOD, 800_000)
    set_budget(conn, Category.FOOD, 900_000)
    set_budget(conn, Category.TRAVEL, 300_000)

    assert list_budgets(conn) == {Category.FOOD: 900_000, Category.TRAVEL: 300_000}
    assert remove_budget(conn, Category.FOOD) is True
    assert remove_budget(conn, Category.FOOD) is False
    assert list_budgets(conn) == {Category.TRAVEL: 300_000}
