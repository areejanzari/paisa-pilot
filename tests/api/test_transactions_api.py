import re
from datetime import date

import pytest
from sqlalchemy import insert

from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.schema import statements, transactions

TWO_DECIMALS = re.compile(r"^-?\d+\.\d{2}$")
CREDIT_ONLY_MESSAGE = "That category is only for money coming in."


def add(conn) -> tuple[int, int]:
    """One November debit and one November credit. Returns their ids."""
    wipe(conn)
    statement_id = conn.execute(
        insert(statements)
        .values(account="a", file_sha256="f" * 64, status="verified")
        .returning(statements.c.id)
    ).scalar_one()
    ids = []
    for n, (direction, paise, narration) in enumerate(
        [("debit", 48_650, "UPI/111/CAFE ONE/x"), ("credit", 5_000_000, "NEFT SALARY ACME")]
    ):
        ids.append(
            conn.execute(
                insert(transactions)
                .values(
                    statement_id=statement_id,
                    account="a",
                    txn_date=date(2026, 11, 5 + n),
                    direction=direction,
                    amount_paise=paise,
                    narration=narration,
                    occurrence=1,
                )
                .returning(transactions.c.id)
            ).scalar_one()
        )
    return ids[0], ids[1]


@pytest.mark.integration
def test_transactions_api_shape(client, conn):
    add(conn)
    response = client.get("/transactions?month=2026-11")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["total"], int) and body["total"] == 2
    assert (body["page"], body["page_size"]) == (1, 50)
    first = body["rows"][0]
    assert first["txn_date"] == "2026-11-06" and first["direction"] == "credit"
    assert all(TWO_DECIMALS.match(r["amount_rupees"]) for r in body["rows"])
    assert body["rows"][1]["amount_rupees"] == "486.50"
    assert client.get("/transactions?month=2026-10").json()["rows"] == []
    assert client.get("/transactions?under=100&q=cafe&day=2026-11-05").json()["total"] == 0
    assert client.get("/transactions?under=500&q=cafe&day=2026-11-05").json()["total"] == 1


@pytest.mark.integration
def test_put_category_changes_the_row(client, conn):
    debit, _ = add(conn)
    response = client.put(f"/transactions/{debit}/category", json={"category": "food"})
    assert (response.status_code, response.json()) == (200, {"changed": 1})
    row = client.get("/transactions?category=food").json()["rows"][0]
    assert (row["id"], row["category"], row["category_source"]) == (debit, "food", "user")


@pytest.mark.integration
def test_debit_cannot_be_salary_over_the_api(client, conn):
    debit, credit = add(conn)
    response = client.put(f"/transactions/{debit}/category", json={"category": "salary"})
    assert (response.status_code, response.json()) == (422, {"detail": CREDIT_ONLY_MESSAGE})
    assert client.get("/transactions?category=salary").json()["total"] == 0
    ok = client.put(f"/transactions/{credit}/category", json={"category": "salary"})
    assert ok.status_code == 200


@pytest.mark.integration
def test_unknown_txn_is_404(client, conn):
    add(conn)
    response = client.put("/transactions/999999999/category", json={"category": "food"})
    assert (response.status_code, response.json()) == (404, {"detail": "no such payment"})


def test_bad_requests_are_422(unit_client):
    assert unit_client.get("/transactions?month=2026-13").status_code == 422
    assert unit_client.get("/transactions?day=nope").status_code == 422
    assert unit_client.get("/transactions?category=nonsense").status_code == 422
    assert unit_client.get("/transactions?under=0").status_code == 422
    assert unit_client.get("/transactions?page=0").status_code == 422
    assert unit_client.get("/transactions?page_size=201").status_code == 422
    assert unit_client.get(f"/transactions?q={'x' * 101}").status_code == 422
    assert (
        unit_client.put("/transactions/1/category", json={"category": "nonsense"}).status_code
        == 422
    )


def test_too_big_page_or_under_is_422_not_500(unit_client):
    assert unit_client.get("/transactions?page=1000001").status_code == 422
    assert unit_client.get(f"/transactions?page={10**20}").status_code == 422
    assert unit_client.get("/transactions?under=1000000001").status_code == 422
    assert unit_client.get(f"/transactions?under={10**20}").status_code == 422


@pytest.mark.integration
def test_too_big_page_or_under_is_422_with_a_database(client, conn):
    add(conn)
    assert client.get(f"/transactions?page={10**20}").status_code == 422
    assert client.get(f"/transactions?under={10**20}").status_code == 422
    # The largest allowed values still answer.
    assert client.get("/transactions?page=1000000").json()["rows"] == []
    assert client.get("/transactions?under=1000000000").json()["total"] == 1  # the debit only


@pytest.mark.integration
def test_under_keeps_only_money_going_out(client, conn):
    """'Under ₹500' means small purchases: a small refund or interest credit is left out."""
    wipe(conn)
    statement_id = conn.execute(
        insert(statements)
        .values(account="a", file_sha256="e" * 64, status="verified")
        .returning(statements.c.id)
    ).scalar_one()
    for n, (direction, paise, narration) in enumerate(
        [
            ("debit", 12_000, "UPI/111/CAFE ONE/x"),
            ("credit", 9_900, "UPI/REFUND/CAFE ONE"),
            ("credit", 4_100, "INT.PD:SAVINGS INTEREST"),
        ]
    ):
        conn.execute(
            insert(transactions).values(
                statement_id=statement_id,
                account="a",
                txn_date=date(2026, 11, 5),
                direction=direction,
                amount_paise=paise,
                narration=narration,
                occurrence=n + 1,
            )
        )
    body = client.get("/transactions?under=500").json()
    assert body["total"] == 1
    assert [r["direction"] for r in body["rows"]] == ["debit"]
    # Asking for credits under ₹500 finds none: "under" is about purchases.
    assert client.get("/transactions?under=500&direction=credit").json()["total"] == 0
    assert client.get("/transactions?direction=credit").json()["total"] == 2
