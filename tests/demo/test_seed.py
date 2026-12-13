from collections import Counter
from datetime import date

import pytest
from sqlalchemy import func, select

from paisa_pilot.categoriser import Category, payee_key
from paisa_pilot.demo.pdf import render_statement
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import reset_demo, seed_demo, wipe
from paisa_pilot.importer import import_statement
from paisa_pilot.storage.payees import clean_name, load_names
from paisa_pilot.storage.preferences import list_budgets, load_settings, set_budget
from paisa_pilot.storage.schema import statements, transactions

pytestmark = pytest.mark.integration

DATA = generate(date(2026, 12, 20))
ROWS = [t for s in DATA.statements for t in s.transactions]


def count(conn, table) -> int:
    return conn.execute(select(func.count()).select_from(table)).scalar_one()


def test_wipe_empties_every_table(conn, statement_pdf):
    import_statement(conn, statement_pdf(), "owner-real")
    set_budget(conn, Category.TRAVEL, 100_000)

    wipe(conn)

    assert (count(conn, statements), count(conn, transactions)) == (0, 0)
    assert list_budgets(conn) == {}


def test_seed_loads_every_statement_and_row(conn):
    wipe(conn)

    result = seed_demo(conn, DATA)

    assert (result.statements, result.transactions) == (12, len(ROWS))
    assert (count(conn, statements), count(conn, transactions)) == (12, len(ROWS))
    periods = conn.execute(
        select(statements.c.period_start, statements.c.period_end, statements.c.status).order_by(
            statements.c.period_start
        )
    ).all()
    assert [tuple(p) for p in periods] == [
        (s.period_start, s.period_end, "verified") for s in DATA.statements
    ]


def test_every_row_gets_its_generated_category(conn):
    reset_demo(conn, DATA)

    stored = conn.execute(select(transactions.c.category, transactions.c.category_source)).all()

    assert {source for _, source in stored} == {"llm"}
    assert Counter(category for category, _ in stored) == Counter(t.category.value for t in ROWS)


def test_seed_saves_demo_settings_and_budgets(conn):
    reset_demo(conn, DATA)

    assert load_settings(conn) == DATA.settings
    assert list_budgets(conn) == DATA.budgets


def test_reset_removes_a_real_upload_and_old_budgets(conn, statement_pdf):
    import_statement(conn, statement_pdf(), "owner-real")
    set_budget(conn, Category.TRAVEL, 100_000)

    reset_demo(conn, DATA)

    accounts = set(conn.execute(select(statements.c.account).distinct()).scalars())
    assert accounts == {"priya-savings"}
    assert list_budgets(conn) == DATA.budgets


def test_reset_twice_gives_the_same_counts(conn):
    first = reset_demo(conn, DATA)
    second = reset_demo(conn, DATA)

    assert first == second
    assert count(conn, transactions) == len(ROWS)


def test_uploading_a_generated_pdf_after_seeding_says_already_imported(conn):
    reset_demo(conn, DATA)

    _, saved = import_statement(conn, render_statement(DATA.statements[-1]), "priya-savings")

    assert saved.already_imported


def test_seed_saves_payee_names(conn):
    wipe(conn)
    seed_demo(conn, DATA)
    names = load_names(conn)
    assert names[payee_key("UPI/DR/1/SWIGGY", "debit")] == "SWIGGY"
    assert payee_key("SMS ALERT CHGS/1", "debit") not in names
    assert payee_key("UPI/DR/1/ANKIT VERMA", "debit") not in names  # a person, not a shop
    assert all(clean_name(name) == name for name in names.values())


def test_seed_marks_ankit(conn):
    from paisa_pilot.storage.ious import list_ious, list_repayments

    reset_demo(conn, DATA)
    [iou] = list_ious(conn)
    assert (iou.kind, iou.owed_paise, iou.person) == ("lent", 6_000_00, "Ankit")
    debit = conn.execute(
        select(
            transactions.c.narration, transactions.c.direction, transactions.c.amount_paise
        ).where(transactions.c.id == iou.txn_id)
    ).one()
    assert (debit.direction, debit.amount_paise) == ("debit", 6_000_00)
    assert "ANKIT VERMA" in debit.narration
    [repayment] = list_repayments(conn)
    assert (repayment.iou_id, repayment.amount_paise) == (iou.id, 2_000_00)


def test_reset_clears_ious(conn):
    from paisa_pilot.storage.ious import add_iou, list_ious

    reset_demo(conn, DATA)
    unmarked = conn.execute(
        select(transactions.c.id).where(
            transactions.c.category == "person_transfer",
            transactions.c.direction == "debit",
            transactions.c.amount_paise == 1_800_00,
        )
    ).scalar_one()
    add_iou(conn, txn_id=unmarked, kind="lent", owed_paise=1_800_00, person="X", note=None)
    reset_demo(conn, DATA)
    assert len(list_ious(conn)) == 1


def test_seed_reads_priya_bills(conn):
    from paisa_pilot.storage.cards import list_bills, list_cards, list_unread

    reset_demo(conn, DATA)

    cards = list_cards(conn)
    assert {(c.label, c.issuer, c.last4, c.payee_match) for c in cards} == {
        ("hdfc-millennia", "hdfc", "4821", "HDFC"),
        ("icici-amazon-pay", "icici", "3307", "ICICI"),
    }
    labels = {c.id: c.label for c in cards}
    stored = {(labels[b.card_id], b.due_date, b.total_paise) for b in list_bills(conn)}
    assert stored == {(b.card_label, b.due_date, b.total_due_paise) for b in DATA.card_bills}
    assert [u.reason for u in list_unread(conn)] == ["no_bill_figures"]


def test_reset_clears_cards_and_bills(conn):
    from paisa_pilot.storage.cards import list_bills, list_cards

    reset_demo(conn, DATA)
    reset_demo(conn, DATA)  # a second reset starts again from nothing: no doubles

    assert len(list_cards(conn)) == 2
    assert len(list_bills(conn)) == len(DATA.card_bills)
