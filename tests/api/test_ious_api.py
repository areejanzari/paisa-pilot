from datetime import date, timedelta

import pytest
from sqlalchemy import insert, select

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.storage.schema import statements, transactions

pytestmark = pytest.mark.integration

YESTERDAY = date.today() - timedelta(days=1)


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(YESTERDAY))
    return conn


def txn_id(conn, category, direction, paise):
    c = transactions.c
    return conn.execute(
        select(c.id)
        .where(c.category == category, c.direction == direction, c.amount_paise == paise)
        .order_by(c.txn_date.desc())
        .limit(1)
    ).scalar_one()


def the_iou(client):
    body = client.get("/ious").json()
    [iou] = body["ious"]
    return iou


def test_list_ious(client, priya_db):
    body = client.get("/ious").json()
    assert body["owed_rupees"] == "4000.00"
    [iou] = body["ious"]
    assert iou["iou"]["person"] == "Ankit"
    assert iou["counterparty"] == "ANKIT VERMA"
    assert [s["credit_rupees"] for s in iou["suggestions"]] == ["1500.00"]
    candidates = client.get("/ious/candidates").json()
    assert [(c["amount_rupees"], c["counterparty"]) for c in candidates] == [
        ("1800.00", "ANKIT VERMA")
    ]


def test_mark_split_and_confirm(client, priya_db):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    body = {"txn_id": split_id, "kind": "split", "person": " Ankit ", "owed_rupees": "900"}
    response = client.post("/ious", json=body)
    assert response.status_code == 201
    assert response.json()["iou"]["owed_rupees"] == "900.00"
    assert response.json()["iou"]["person"] == "Ankit"
    assert client.post("/ious", json=body).status_code == 409
    assert client.get("/ious/candidates").json() == []

    ious = client.get("/ious").json()["ious"]
    lent = next(i for i in ious if i["iou"]["kind"] == "lent")
    credit = lent["suggestions"][0]["txn_id"]
    response = client.post(f"/ious/{lent['iou']['id']}/repayments", json={"txn_id": credit})
    assert response.status_code == 201
    assert response.json()["outstanding_rupees"] == "2500.00"
    assert client.get("/ious").json()["owed_rupees"] == "3400.00"  # 2,500 + 900


def test_lent_owes_the_whole_transfer(client, priya_db):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    response = client.post("/ious", json={"txn_id": split_id, "kind": "lent", "person": "A"})
    assert response.status_code == 201
    assert response.json()["iou"]["owed_rupees"] == "1800.00"


@pytest.mark.parametrize(
    "extra, code",
    [
        ({"kind": "split", "owed_rupees": "1800.01"}, 422),
        ({"kind": "split", "owed_rupees": "0"}, 422),
        ({"kind": "split"}, 422),
        ({"kind": "lent", "owed_rupees": "100"}, 422),
        ({"kind": "lent", "person": "   "}, 422),
        ({"kind": "lent", "person": "x" * 41}, 422),
        ({"kind": "gift"}, 422),
    ],
)
def test_mark_refusals(client, priya_db, extra, code):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    body = {"txn_id": split_id, "person": "Ankit", **extra}
    assert client.post("/ious", json=body).status_code == code


def test_only_transfers_to_people_can_be_marked(client, priya_db):
    rent = txn_id(priya_db, "rent", "debit", 22_000_00)
    body = {"txn_id": rent, "kind": "lent", "person": "Ankit"}
    assert client.post("/ious", json=body).status_code == 422
    body = {"txn_id": 10**9, "kind": "lent", "person": "Ankit"}
    assert client.post("/ious", json=body).status_code == 404


def test_repayment_refusals(client, priya_db):
    iou = the_iou(client)
    url = f"/ious/{iou['iou']['id']}/repayments"
    rent = txn_id(priya_db, "rent", "debit", 22_000_00)
    assert client.post(url, json={"txn_id": rent}).status_code == 422  # not money back
    credit = iou["suggestions"][0]["txn_id"]
    assert client.post(url, json={"txn_id": credit, "amount_rupees": "1500.01"}).status_code == 422
    assert client.post(url, json={"txn_id": credit, "amount_rupees": "0"}).status_code == 422
    assert client.post(url, json={"txn_id": credit, "amount_rupees": "500"}).status_code == 201
    assert client.post(url, json={"txn_id": credit}).status_code == 409
    confirmed = iou["repayments"][0]["txn_id"]
    assert client.post(url, json={"txn_id": confirmed}).status_code == 409
    assert client.post("/ious/999999/repayments", json={"txn_id": credit}).status_code == 404
    assert client.post(url, json={"txn_id": 10**9}).status_code == 404


def later_credit(conn, rupees, narration="UPI/CR/999/ANKIT VERMA", day=YESTERDAY):
    """A credit (by default from Ankit, dated yesterday, after every transfer in Priya's data)."""
    statement_id = conn.execute(select(statements.c.id).order_by(statements.c.id.desc())).first()[0]
    return conn.execute(
        insert(transactions)
        .values(
            statement_id=statement_id,
            account="priya-savings",
            txn_date=day,
            narration=narration,
            direction="credit",
            amount_paise=rupees * 100,
            occurrence=1,
            category="person_transfer",
            category_source="llm",
        )
        .returning(transactions.c.id)
    ).scalar_one()


def test_repayment_cannot_be_dated_before_the_transfer(client, priya_db):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    body = {"txn_id": split_id, "kind": "split", "person": "Ankit", "owed_rupees": "100"}
    new = client.post("/ious", json=body).json()
    # The ₹1,500 credit came before the ₹1,800 transfer, so it can't repay it.
    lent = next(i for i in client.get("/ious").json()["ious"] if i["iou"]["kind"] == "lent")
    credit = lent["suggestions"][0]["txn_id"]
    url = f"/ious/{new['iou']['id']}/repayments"
    assert client.post(url, json={"txn_id": credit}).status_code == 422


def test_repayment_above_what_is_owed(client, priya_db):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    body = {"txn_id": split_id, "kind": "split", "person": "Ankit", "owed_rupees": "100"}
    new = client.post("/ious", json=body).json()
    credit = later_credit(priya_db, 500)
    url = f"/ious/{new['iou']['id']}/repayments"
    assert client.post(url, json={"txn_id": credit, "amount_rupees": "100.01"}).status_code == 422
    response = client.post(url, json={"txn_id": credit})
    assert response.status_code == 201
    assert response.json()["repaid_rupees"] == "100.00"  # the smaller of ₹500 and ₹100 owed
    # ₹400 of the credit is left, and the lent IOU may still use it.
    lent = next(i for i in client.get("/ious").json()["ious"] if i["iou"]["kind"] == "lent")
    assert [s["unused_rupees"] for s in lent["suggestions"] if s["txn_id"] == credit] == ["400.00"]
    lent_url = f"/ious/{lent['iou']['id']}/repayments"
    assert (
        client.post(lent_url, json={"txn_id": credit, "amount_rupees": "400.01"}).status_code == 422
    )
    assert client.post(lent_url, json={"txn_id": credit}).status_code == 201


def test_undo_a_repayment(client, priya_db):
    iou = the_iou(client)
    credit = iou["suggestions"][0]["txn_id"]
    url = f"/ious/{iou['iou']['id']}/repayments"
    assert client.post(url, json={"txn_id": credit, "amount_rupees": "1000"}).status_code == 201
    assert client.delete(f"{url}/{credit}").status_code == 204
    assert client.delete(f"{url}/{credit}").status_code == 404
    assert client.get("/ious").json()["owed_rupees"] == "4000.00"


def test_unmark_and_dismiss(client, priya_db):
    iou = the_iou(client)
    iou_id, credit = iou["iou"]["id"], iou["suggestions"][0]["txn_id"]
    url = f"/ious/{iou_id}/suggestions/{credit}/dismiss"
    assert client.post(url).status_code == 204
    assert the_iou(client)["suggestions"] == []
    assert client.post(url).status_code == 404
    assert client.delete(f"/ious/{iou_id}").status_code == 204
    assert client.delete(f"/ious/{iou_id}").status_code == 404
    assert client.get("/ious").json() == {"ious": [], "owed_rupees": "0.00"}


def test_a_repayment_worded_differently_can_be_confirmed(client, priya_db):
    """Banks word the same person differently; the owner decides what counts."""
    iou = the_iou(client)
    credit = later_credit(priya_db, 500, narration="NEFT/CR/77/A VERMA HDFC0001")
    assert credit not in [s["txn_id"] for s in the_iou(client)["suggestions"]]
    url = f"/ious/{iou['iou']['id']}/repayments"
    response = client.post(url, json={"txn_id": credit})
    assert response.status_code == 201
    assert response.json()["outstanding_rupees"] == "3500.00"


def test_money_received_before_the_transfer_is_refused(client, priya_db):
    split_id = txn_id(priya_db, "person_transfer", "debit", 1_800_00)
    body = {"txn_id": split_id, "kind": "lent", "person": "Ankit"}
    new = client.post("/ious", json=body).json()
    early = later_credit(priya_db, 100, day=date(2020, 1, 1))
    url = f"/ious/{new['iou']['id']}/repayments"
    assert client.post(url, json={"txn_id": early}).status_code == 422
