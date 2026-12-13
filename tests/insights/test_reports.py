from datetime import date

import pytest

from paisa_pilot.categoriser import payee_key
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.importer import import_statement
from paisa_pilot.insights.reports import (
    coverage_now,
    load_periods,
    loans_now,
    odd_charges_now,
    recurring_now,
    spending_now,
    summary_of,
)
from paisa_pilot.storage.loans import add_loan, dismiss, dismissed_keys, list_loans
from paisa_pilot.storage.payees import save_name

pytestmark = pytest.mark.integration

END = date(2026, 12, 20)


@pytest.fixture
def priya_db(conn):
    wipe(conn)  # rolled back after the test
    seed_demo(conn, generate(END))
    return conn


def test_empty_database_gives_nothing(conn):
    wipe(conn)
    assert spending_now(conn, END) is None
    assert summary_of(conn, date(2026, 11, 1), END) is None
    assert coverage_now(conn, END) == []


def test_reports_on_priya(priya_db):
    month = spending_now(priya_db, END)
    assert (month.month, month.data_to, month.has_usual) == (date(2026, 12, 1), END, True)
    assert month.behind == () and month.gaps == ()
    assert [line.category for line in month.lines if line.nudge_ready] == ["food"]
    november = summary_of(priya_db, date(2026, 11, 1), END)
    assert november.complete and november.gaps == ()
    assert sum(line.total_paise for line in november.lines) == november.debits_paise
    assert summary_of(priya_db, date(2027, 1, 1), END) is None
    [c] = coverage_now(priya_db, END)
    assert c.gaps == () and not c.stale


def test_load_periods_matches_statements(priya_db):
    periods = load_periods(priya_db)
    assert len(periods) == 12
    assert periods[-1].end == END


def test_an_account_far_behind_is_listed(priya_db, statement_pdf):
    # The invented test statement covers Nov 2026 only, under a second account.
    import_statement(priya_db, statement_pdf(), "old-account")
    month = spending_now(priya_db, END)
    assert month.behind == ("old-account",)
    assert month.accounts == ("priya-savings",)
    assert month.data_to == END


def test_past_month_runs_to_its_last_day_when_later_data_exists(priya_db):
    # Priya's August has no transaction on Aug 31, but September is uploaded.
    august = summary_of(priya_db, date(2026, 8, 1), END)
    assert (august.data_to, august.complete) == (date(2026, 8, 31), True)


def test_summary_uses_stored_names(priya_db):
    rent = next(
        t
        for s in generate(END).statements
        for t in s.transactions
        if t.narration.endswith("/SHARMA RENTALS")
    )
    save_name(priya_db, payee_key(rent.narration, str(rent.direction)), "Sharma Rentals", "user")
    november = summary_of(priya_db, date(2026, 11, 1), END)
    assert november.biggest[0].merchant == "Sharma Rentals"
    assert "Sharma Rentals" in [m.merchant for m in november.merchants]


def test_recurring_alerts_and_loans_on_priya(priya_db):
    report = recurring_now(priya_db, END)
    assert len(report.subscriptions.active) == 7
    assert report.subscriptions.price_rises == 1
    assert sorted(a.kind for a in odd_charges_now(priya_db, END)) == [
        "duplicate",
        "new_fee",
        "new_fee",
    ]
    loans = loans_now(priya_db, END)
    assert loans.loans == () and [p.name for p in loans.proposals] == ["BAJAJ FINANCE"]


def test_confirmed_loan_leaves_proposals(priya_db):
    proposal = loans_now(priya_db, END).proposals[0]
    add_loan(
        priya_db,
        payee_key=proposal.payee_key,
        lender="Bajaj Finance",
        kind="personal",
        purpose=None,
        rate_bps=1400,
        outstanding_paise=150_000_00,
        remaining_months=20,
        emi_paise=proposal.median_paise,
        as_of=END,
    )
    loans = loans_now(priya_db, END)
    assert loans.proposals == ()
    assert [s.terms.lender for s in loans.loans] == ["Bajaj Finance"]


def test_dismissed_alert_is_gone(priya_db):
    duplicate = next(a for a in odd_charges_now(priya_db, END) if a.kind == "duplicate")
    dismiss(priya_db, duplicate.key)
    assert duplicate.key not in [a.key for a in odd_charges_now(priya_db, END)]


def test_summary_splits_recurring_on_priya(priya_db):
    november = summary_of(priya_db, date(2026, 11, 1), END)
    assert november.recurring_paise >= 22_000_00  # rent at least
    assert november.recurring_paise + november.one_off_paise == november.spending_paise


def test_reset_clears_loans_and_dismissals(priya_db):
    dismiss(priya_db, "duplicate:1")
    proposal = loans_now(priya_db, END).proposals[0]
    add_loan(
        priya_db,
        payee_key=proposal.payee_key,
        lender="Bajaj Finance",
        kind="personal",
        purpose=None,
        rate_bps=1400,
        outstanding_paise=150_000_00,
        remaining_months=20,
        emi_paise=proposal.median_paise,
        as_of=END,
    )
    wipe(priya_db)
    assert list_loans(priya_db) == [] and dismissed_keys(priya_db) == set()


def test_money_ahead_on_priya(priya_db):
    from paisa_pilot.insights.reports import (
        emergency_now,
        forecast_now,
        iou_candidates,
        ious_now,
    )

    report = ious_now(priya_db, END)
    [status] = report.ious
    assert (status.iou.person, status.lent_on, status.outstanding_paise) == (
        "Ankit",
        date(2026, 8, 14),
        4_000_00,
    )
    assert report.owed_paise == 4_000_00
    assert [(s.txn_date, s.unused_paise) for s in status.suggestions] == [
        (date(2026, 10, 9), 1_500_00)
    ]
    [candidate] = iou_candidates(priya_db, END)
    assert (candidate.txn_date, candidate.amount_paise) == (date(2026, 11, 20), 1_800_00)

    f = forecast_now(priya_db, END)
    assert (f.as_of, f.salary_date, f.salary_day_source) == (END, date(2027, 1, 1), "history")
    assert [e.name for e in f.expected] == ["JIOHOTSTAR", "AIRTEL POSTPAID", "APPLE ICLOUD"]
    assert f.card_bills_tracked is True  # Priya's cards come with Module 6
    assert f.forecast_paise == f.balance_paise - f.expected_paise - f.card_bills_paise

    cover = emergency_now(priya_db, END)
    assert len(cover.months_used) == 3
    assert cover.cover_months is not None and cover.target_months == 6
    assert [b.account for b in cover.balances] == ["priya-savings"]


def test_marking_moves_money_out_of_spending(priya_db):
    from paisa_pilot.storage.ious import delete_iou, list_ious

    august = date(2026, 8, 1)
    marked = summary_of(priya_db, august, END)
    owed = next(line for line in marked.lines if line.category == "owed_to_me")
    assert (owed.total_paise, owed.counted) == (6_000_00, False)
    assert sum(line.total_paise for line in marked.lines) == marked.debits_paise
    [iou] = list_ious(priya_db)
    delete_iou(priya_db, iou.id)
    unmarked = summary_of(priya_db, august, END)
    assert unmarked.spending_paise - marked.spending_paise == 6_000_00


def test_empty_database_money_ahead(conn):
    from paisa_pilot.insights.reports import emergency_now, forecast_now, ious_now

    wipe(conn)
    assert emergency_now(conn, END) is None
    assert forecast_now(conn, END) is None
    assert ious_now(conn, END).ious == ()
