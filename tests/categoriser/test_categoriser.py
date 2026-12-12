from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from paisa_pilot.categoriser import (
    Answer,
    Category,
    Item,
    backfill_names,
    categorise,
    checked,
    payee_key,
    recheck,
)
from paisa_pilot.storage.payees import load_names, save_name
from paisa_pilot.storage.schema import statements, transactions

# --- No database needed: these run in CI too ---


def test_the_same_payee_gives_the_same_key_whatever_the_reference():
    first = payee_key("UPI/DR/111222333444/TEA STALL/ABCD/Q11@pq", "debit")
    second = payee_key("upi/dr/555666777888/Tea Stall/ABCD/Q99@pq", "debit")

    assert first == second


def test_a_credit_and_a_debit_with_the_same_text_are_different_payees():
    assert payee_key("NEFT ACME LTD", "credit") != payee_key("NEFT ACME LTD", "debit")


def test_different_payees_give_different_keys():
    assert payee_key("UPI/DR/1/TEA STALL", "debit") != payee_key("UPI/DR/1/BOOK HOUSE", "debit")


def test_card_payment_and_self_transfer_exist():
    assert Category("card_payment") is Category.CARD_PAYMENT
    assert Category("self_transfer") is Category.SELF_TRANSFER


def test_a_credit_only_category_on_a_debit_becomes_unknown():
    assert checked(Category.SALARY, "debit") is Category.UNKNOWN
    assert checked(Category.SALARY, "credit") is Category.SALARY
    assert checked(Category.FOOD, "debit") is Category.FOOD


# --- Against Postgres ---

ACCOUNT = "test-categorise"


class FakeModel:
    """Answers from a fixed table keyed by a word in the narration, and records what it saw."""

    def __init__(self, answers: dict[str, Category]):
        self.answers = answers
        self.seen: list[Item] = []

    def __call__(self, items: list[Item]) -> dict[int, Category]:
        self.seen.extend(items)
        result = {}
        for item in items:
            for word, category in self.answers.items():
                if word in item.text:
                    result[item.id] = category
        return result


def add_rows(conn, *rows: tuple[str, str], account: str = ACCOUNT) -> list[int]:
    """Insert (narration, direction) rows under one statement and return their ids."""
    statement_id = conn.execute(
        insert(statements)
        .values(account=account, file_sha256=uuid4().hex * 2, status="verified")
        .returning(statements.c.id)
    ).scalar_one()
    ids = []
    for day, (narration, direction) in enumerate(rows, start=1):
        ids.append(
            conn.execute(
                insert(transactions)
                .values(
                    statement_id=statement_id,
                    account=account,
                    txn_date=date(2026, 11, day),
                    narration=narration,
                    direction=direction,
                    amount_paise=10_000,
                    occurrence=1,
                )
                .returning(transactions.c.id)
            ).scalar_one()
        )
    return ids


def category_of(conn, row_id: int) -> tuple[str | None, str | None]:
    row = conn.execute(
        select(transactions.c.category, transactions.c.category_source).where(
            transactions.c.id == row_id
        )
    ).one()
    return row.category, row.category_source


@pytest.mark.integration
def test_empty_rows_get_the_models_category(conn):
    (row,) = add_rows(conn, ("UPI/DR/123/TEA STALL/ABCD", "debit"))

    result = categorise(conn, FakeModel({"TEA STALL": Category.FOOD}), ACCOUNT)

    assert category_of(conn, row) == ("food", "llm")
    assert (result.from_model, result.from_earlier, result.left_empty) == (1, 0, 0)


@pytest.mark.integration
def test_a_payee_seen_twice_is_asked_about_once(conn):
    first, second = add_rows(
        conn, ("UPI/DR/111/TEA STALL/ABCD", "debit"), ("UPI/DR/222/TEA STALL/ABCD", "debit")
    )
    model = FakeModel({"TEA STALL": Category.FOOD})

    categorise(conn, model, ACCOUNT)

    assert len(model.seen) == 1
    assert category_of(conn, first) == category_of(conn, second) == ("food", "llm")


@pytest.mark.integration
def test_an_earlier_decision_is_reused_without_asking(conn):
    (old,) = add_rows(conn, ("UPI/DR/111/TEA STALL/ABCD", "debit"))
    categorise(conn, FakeModel({"TEA STALL": Category.FOOD}), ACCOUNT)
    (new,) = add_rows(conn, ("UPI/DR/999/TEA STALL/ABCD", "debit"))
    model = FakeModel({})

    result = categorise(conn, model, ACCOUNT)

    assert model.seen == []
    assert category_of(conn, new) == ("food", "llm")
    assert result.from_earlier == 1


@pytest.mark.integration
def test_a_user_correction_is_never_changed_and_wins_for_the_same_payee(conn):
    corrected, new = add_rows(
        conn, ("UPI/DR/111/R KUMAR/ABCD", "debit"), ("UPI/DR/222/R KUMAR/ABCD", "debit")
    )
    conn.execute(
        update(transactions)
        .where(transactions.c.id == corrected)
        .values(category="rent", category_source="user")
    )

    categorise(conn, FakeModel({"R KUMAR": Category.PERSON_TRANSFER}), ACCOUNT)

    assert category_of(conn, corrected) == ("rent", "user")
    assert category_of(conn, new) == ("rent", "user")


@pytest.mark.integration
def test_the_model_sees_masked_narrations_only(conn):
    add_rows(conn, ("UPI/DR/123456789012/A SHOP/ABCD/9876543210@pq", "debit"))
    model = FakeModel({})

    categorise(conn, model, ACCOUNT)

    (item,) = model.seen
    assert "123456789012" not in item.text
    assert "9876543210" not in item.text
    assert "A SHOP" in item.text


@pytest.mark.integration
def test_a_payee_the_model_skips_stays_empty_for_the_next_run(conn):
    (row,) = add_rows(conn, ("UPI/DR/123/MYSTERY/ABCD", "debit"))

    result = categorise(conn, FakeModel({}), ACCOUNT)

    assert category_of(conn, row) == (None, None)
    assert result.left_empty == 1


@pytest.mark.integration
def test_salary_on_a_debit_is_stored_as_unknown(conn):
    (row,) = add_rows(conn, ("NEFT/SALARY ADVANCE TO COOK", "debit"))

    categorise(conn, FakeModel({"SALARY": Category.SALARY}), ACCOUNT)

    assert category_of(conn, row) == ("unknown", "llm")


@pytest.mark.integration
def test_other_accounts_are_left_alone(conn):
    (other,) = add_rows(conn, ("UPI/DR/1/TEA STALL/ABCD", "debit"), account="test-categorise-b")
    add_rows(conn, ("UPI/DR/2/BOOK HOUSE/ABCD", "debit"))

    categorise(conn, FakeModel({"TEA STALL": Category.FOOD}), ACCOUNT)

    assert category_of(conn, other) == (None, None)


@pytest.mark.integration
def test_a_category_without_a_source_is_refused(conn):
    (row,) = add_rows(conn, ("UPI/DR/1/TEA STALL/ABCD", "debit"))

    with pytest.raises(IntegrityError):
        conn.execute(update(transactions).where(transactions.c.id == row).values(category="food"))


@pytest.mark.integration
def test_recheck_clears_model_labels_but_keeps_corrections(conn):
    model_row, user_row = add_rows(
        conn, ("CC PAYMENT HDFC", "debit"), ("CC PAYMENT ICICI", "debit")
    )
    categorise(conn, FakeModel({"CC PAYMENT": Category.BILLS}), ACCOUNT)
    conn.execute(
        update(transactions)
        .where(transactions.c.id == user_row)
        .values(category="bills", category_source="user")
    )

    cleared = recheck(conn, [Category.BILLS], ACCOUNT)

    assert cleared == 1
    assert category_of(conn, model_row) == (None, None)
    assert category_of(conn, user_row) == ("bills", "user")


@pytest.mark.integration
def test_recheck_leaves_other_categories_and_accounts_alone(conn):
    (food,) = add_rows(conn, ("UPI/DR/1/TEA STALL/ABCD", "debit"))
    (other,) = add_rows(conn, ("CC PAYMENT AXIS", "debit"), account="test-categorise-b")
    categorise(
        conn,
        FakeModel({"TEA STALL": Category.FOOD, "CC PAYMENT": Category.BILLS}),
        None,
    )

    recheck(conn, [Category.BILLS], ACCOUNT)

    assert category_of(conn, food) == ("food", "llm")
    assert category_of(conn, other) == ("bills", "llm")


class NamingModel:
    """Answers every item with a fixed Answer per word in the narration."""

    def __init__(self, answers: dict[str, Answer]):
        self.answers = answers
        self.seen: list[Item] = []

    def __call__(self, items):
        self.seen.extend(items)
        return {
            item.id: answer
            for item in items
            for word, answer in self.answers.items()
            if word in item.text
        }


@pytest.mark.integration
def test_categorise_saves_cleaned_names(conn):
    tea, shop = add_rows(
        conn, ("UPI/DR/123/TEA STALL", "debit"), ("UPI/DR/124/BOOK HOUSE", "debit")
    )
    model = NamingModel(
        {
            "TEA STALL": Answer(Category.FOOD, "Tea Stall"),
            "BOOK HOUSE": Answer(Category.SHOPPING, "x@ybl"),
        }
    )

    categorise(conn, model, ACCOUNT)

    names = load_names(conn)
    assert names[payee_key("UPI/DR/123/TEA STALL", "debit")] == "Tea Stall"
    assert payee_key("UPI/DR/124/BOOK HOUSE", "debit") not in names
    assert category_of(conn, shop) == ("shopping", "llm")


@pytest.mark.integration
def test_bare_category_answers_still_work(conn):
    (row,) = add_rows(conn, ("UPI/DR/123/TEA STALL", "debit"))

    categorise(conn, FakeModel({"TEA STALL": Category.FOOD}), ACCOUNT)

    assert category_of(conn, row) == ("food", "llm")
    assert payee_key("UPI/DR/123/TEA STALL", "debit") not in load_names(conn)


@pytest.mark.integration
def test_backfill_names_keeps_categories_and_user_names(conn):
    tea, shop, _ = add_rows(
        conn,
        ("UPI/DR/123/TEA STALL", "debit"),
        ("UPI/DR/124/BOOK HOUSE", "debit"),
        ("UPI/DR/125/NOT LABELLED", "debit"),
    )
    conn.execute(
        update(transactions)
        .where(transactions.c.id.in_([tea, shop]))
        .values(category="food", category_source="user")
    )
    book_key = payee_key("UPI/DR/124/BOOK HOUSE", "debit")
    save_name(conn, book_key, "My Bookshop", "user")
    model = NamingModel(
        {
            "TEA STALL": Answer(Category.SHOPPING, "Tea Stall"),
            "BOOK HOUSE": Answer(Category.SHOPPING, "Book House"),
            "NOT LABELLED": Answer(Category.SHOPPING, "Not Labelled"),
        }
    )

    saved = backfill_names(conn, model, ACCOUNT)

    assert saved == 1
    assert [item.text for item in model.seen] == ["UPI/DR/123/TEA STALL"]
    names = load_names(conn)
    assert names[payee_key("UPI/DR/123/TEA STALL", "debit")] == "Tea Stall"
    assert names[book_key] == "My Bookshop"
    assert category_of(conn, tea) == ("food", "user")


@pytest.mark.integration
def test_person_names_are_not_saved(conn):
    add_rows(conn, ("UPI/DR/123/ANKIT VERMA", "debit"), ("UPI/DR/124/MY OTHER AC", "debit"))
    model = NamingModel(
        {
            "ANKIT": Answer(Category.PERSON_TRANSFER, "Ankit Verma"),
            "OTHER AC": Answer(Category.SELF_TRANSFER, "Own Account"),
        }
    )

    categorise(conn, model, ACCOUNT)

    names = load_names(conn)
    assert payee_key("UPI/DR/123/ANKIT VERMA", "debit") not in names
    assert payee_key("UPI/DR/124/MY OTHER AC", "debit") not in names


@pytest.mark.integration
def test_backfill_skips_transfers_to_people(conn):
    (row,) = add_rows(conn, ("UPI/DR/123/ANKIT VERMA", "debit"))
    conn.execute(
        update(transactions)
        .where(transactions.c.id == row)
        .values(category="person_transfer", category_source="llm")
    )
    model = NamingModel({"ANKIT": Answer(Category.PERSON_TRANSFER, "Ankit Verma")})

    assert backfill_names(conn, model, ACCOUNT) == 0
    assert model.seen == []
