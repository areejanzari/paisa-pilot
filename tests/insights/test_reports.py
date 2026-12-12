from datetime import date

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.importer import import_statement
from paisa_pilot.insights.reports import coverage_now, load_periods, spending_now, summary_of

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
