from datetime import date, timedelta

import pytest
from fastapi import HTTPException

from paisa_pilot.api.loans import bps_from_percent
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe

YESTERDAY = date.today() - timedelta(days=1)


@pytest.mark.parametrize("text, bps", [("10.5", 1050), ("0", 0), ("50", 5000), (" 7.25 ", 725)])
def test_rate_text_parsing(text, bps):
    assert bps_from_percent(text) == bps


@pytest.mark.parametrize("text", ["50.01", "-1", "1.234", "abc", "", "100"])
def test_bad_rates_are_refused(text):
    with pytest.raises(HTTPException) as error:
        bps_from_percent(text)
    assert error.value.status_code == 422


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    return conn


def loan_body(payee_key, **extra):
    return {
        "payee_key": payee_key,
        "lender": "Bajaj Finance",
        "kind": "personal",
        "rate_pct": "11.5",
        "outstanding_rupees": "150000",
        "remaining_months": 20,
        "as_of": YESTERDAY.isoformat(),
        **extra,
    }


@pytest.mark.integration
def test_create_loan_from_proposal_and_prepay(client, priya_db):
    [proposal] = client.get("/loans").json()["proposals"]
    response = client.post("/loans", json=loan_body(proposal["payee_key"]))
    assert response.status_code == 201
    loan = response.json()
    assert loan["terms"]["emi_rupees"] == "8450.00"
    assert loan["terms"]["rate_pct"] == "11.5"
    assert client.get("/loans").json()["proposals"] == []
    assert client.post("/loans", json=loan_body(proposal["payee_key"])).status_code == 409

    loan_id = loan["terms"]["id"]
    prepay = client.get(
        f"/loans/{loan_id}/prepay", params={"amount_rupees": "20000", "return_rate_pct": "8"}
    )
    assert prepay.status_code == 200
    assert {
        "interest_saved_rupees",
        "invest_growth_rupees",
        "loan_rate_pct",
        "return_rate_pct",
    } <= set(prepay.json())
    too_much = client.get(
        f"/loans/{loan_id}/prepay", params={"amount_rupees": "150000.01", "return_rate_pct": "8"}
    )
    assert too_much.status_code == 422


@pytest.mark.integration
def test_unknown_payee_needs_an_emi(client, priya_db):
    body = loan_body("debit:NOT A LOAN")
    assert client.post("/loans", json=body).status_code == 404
    response = client.post("/loans", json={**body, "emi_rupees": "5000"})
    assert response.status_code == 201


@pytest.mark.integration
def test_emi_that_does_not_cover_interest_is_refused(client, priya_db):
    body = loan_body("debit:NOT A LOAN", emi_rupees="100", outstanding_rupees="1000000")
    response = client.post("/loans", json=body)
    assert response.status_code == 422
    assert "does not cover" in response.json()["detail"]


@pytest.mark.integration
def test_update_and_delete_loan(client, priya_db):
    created = client.post("/loans", json=loan_body("debit:X", emi_rupees="9000")).json()
    loan_id = created["terms"]["id"]
    changed = client.put(f"/loans/{loan_id}", json=loan_body("debit:X", rate_pct="10"))
    assert changed.status_code == 200
    assert changed.json()["terms"]["rate_pct"] == "10"
    assert changed.json()["terms"]["emi_rupees"] == "9000.00"  # kept when not given
    assert client.put("/loans/999999999", json=loan_body("debit:X")).status_code == 404
    assert client.delete(f"/loans/{loan_id}").status_code == 204
    assert client.delete(f"/loans/{loan_id}").status_code == 404
    assert (
        client.get("/loans/999999999/prepay?amount_rupees=1&return_rate_pct=8").status_code == 404
    )
