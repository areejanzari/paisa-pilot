import pytest
from fastapi import HTTPException
from sqlalchemy import delete

from paisa_pilot.api import create_app
from paisa_pilot.api.preferences import paise_from_rupees
from paisa_pilot.storage.schema import budgets, settings


@pytest.mark.parametrize(
    ("text", "paise"), [("8000", 800_000), ("8000.5", 800_050), ("0.01", 1), (" 12.30 ", 1_230)]
)
def test_rupees_parse_exactly(text, paise):
    assert paise_from_rupees(text) == paise


@pytest.mark.parametrize("text", ["-5", "1.234", "abc", "", "1e3", "NaN", "Infinity"])
def test_bad_rupees_are_refused(text):
    with pytest.raises(HTTPException) as error:
        paise_from_rupees(text)
    assert error.value.status_code == 422


@pytest.mark.parametrize("mode", ["real", "demo"])
def test_both_modes_have_settings_and_budgets(mode):
    app = create_app(mode)
    paths = set(app.openapi()["paths"])

    assert {"/statements", "/settings", "/budgets", "/health"} <= paths
    assert app.state.mode == mode


def test_unknown_budget_category_is_refused(unit_client):
    response = unit_client.put("/budgets/pizza", json={"monthly_limit_rupees": "1"})

    assert response.status_code == 422


@pytest.mark.integration
def test_settings_put_then_get(client, conn):
    conn.execute(delete(settings))
    body = client.get("/settings").json() | {"salary_day": 1}

    assert client.put("/settings", json=body).status_code == 200
    assert client.get("/settings").json()["salary_day"] == 1


@pytest.mark.integration
def test_bad_settings_leave_stored_ones_unchanged(client):
    before = client.get("/settings").json()

    assert client.put("/settings", json=before | {"salary_day": 32}).status_code == 422
    assert (
        client.put("/settings", json=before | {"essential_categories": ["pizza"]}).status_code
        == 422
    )
    assert client.get("/settings").json() == before


@pytest.mark.integration
def test_budget_lifecycle(client, conn):
    conn.execute(delete(budgets))

    put = client.put("/budgets/food", json={"monthly_limit_rupees": "8000"})
    assert put.status_code == 200
    assert put.json() == {"food": "8000.00"}
    assert client.get("/budgets").json() == {"food": "8000.00"}
    assert client.delete("/budgets/food").status_code == 204
    assert client.delete("/budgets/food").status_code == 404


@pytest.mark.integration
def test_zero_budget_is_refused(client):
    assert client.put("/budgets/food", json={"monthly_limit_rupees": "0"}).status_code == 422
