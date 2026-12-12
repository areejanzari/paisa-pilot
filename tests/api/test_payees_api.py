import pytest

from paisa_pilot.storage.payees import load_names, save_name

KEY = "debit:UPI DR SWIGGY"


@pytest.mark.integration
def test_put_payee_name_is_saved_as_the_users(client, conn):
    response = client.put("/payees/name", json={"payee_key": KEY, "name": "  Swiggy  "})
    assert response.status_code == 200
    assert response.json() == {"payee_key": KEY, "name": "Swiggy"}
    assert not save_name(conn, KEY, "Swiggy Ltd", "llm")
    assert load_names(conn)[KEY] == "Swiggy"


@pytest.mark.parametrize("name", ["a@b", "Shop 24", "", "X" * 41])
def test_put_payee_name_rejects_junk(unit_client, name):
    response = unit_client.put("/payees/name", json={"payee_key": KEY, "name": name})
    assert response.status_code == 422


def test_put_payee_name_needs_a_key(unit_client):
    response = unit_client.put("/payees/name", json={"payee_key": " ", "name": "Swiggy"})
    assert response.status_code == 422
