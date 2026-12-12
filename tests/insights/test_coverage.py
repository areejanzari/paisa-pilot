from datetime import date

from paisa_pilot.insights.coverage import Gap, check_coverage, covers, gaps_overlapping
from paisa_pilot.insights.data import Period

SEP = Period("a", date(2026, 9, 1), date(2026, 9, 30))
NOV = Period("a", date(2026, 11, 1), date(2026, 11, 30))


def test_gap_between_statements():
    [c] = check_coverage([SEP, NOV], today=date(2026, 12, 5), stale_days=10)
    assert c.gaps == (Gap("a", date(2026, 10, 1), date(2026, 10, 31)),)
    assert (c.account, c.first_day, c.last_day) == ("a", date(2026, 9, 1), date(2026, 11, 30))
    assert (c.days_old, c.stale) == (5, False)


def test_overlapping_and_touching_periods_have_no_gap():
    periods = [SEP, Period("a", date(2026, 9, 25), date(2026, 10, 31)), NOV]
    [c] = check_coverage(periods, date(2026, 12, 1), 10)
    assert c.gaps == ()


def test_a_period_inside_another_does_not_hide_a_later_gap():
    periods = [
        Period("a", date(2026, 9, 1), date(2026, 10, 31)),
        Period("a", date(2026, 9, 10), date(2026, 9, 20)),
        Period("a", date(2026, 11, 5), date(2026, 11, 30)),
    ]
    [c] = check_coverage(periods, date(2026, 12, 1), 10)
    assert c.gaps == (Gap("a", date(2026, 11, 1), date(2026, 11, 4)),)


def test_periods_out_of_order_are_sorted_first():
    [c] = check_coverage([NOV, SEP], date(2026, 12, 1), 10)
    assert c.gaps == (Gap("a", date(2026, 10, 1), date(2026, 10, 31)),)


def test_stale_after_stale_days():
    [c] = check_coverage([NOV], date(2026, 12, 11), 10)
    assert (c.days_old, c.stale) == (11, True)
    [c] = check_coverage([NOV], date(2026, 12, 10), 10)
    assert (c.days_old, c.stale) == (10, False)


def test_accounts_checked_separately():
    periods = [SEP, NOV, Period("b", date(2026, 9, 1), date(2026, 11, 30))]
    a, b = check_coverage(periods, date(2026, 12, 1), 10)
    assert (a.account, b.account) == ("a", "b")
    assert len(a.gaps) == 1 and b.gaps == ()


def test_gaps_overlapping_window_and_covers():
    [c] = check_coverage([SEP, NOV], date(2026, 12, 1), 10)
    assert gaps_overlapping([c], date(2026, 10, 15), date(2026, 11, 5)) == [c.gaps[0]]
    assert gaps_overlapping([c], date(2026, 11, 1), date(2026, 11, 30)) == []
    assert covers(c, date(2026, 11, 1), date(2026, 11, 30))
    assert not covers(c, date(2026, 10, 1), date(2026, 10, 31))
    assert not covers(c, date(2026, 8, 1), date(2026, 8, 31))
    assert not covers(c, date(2026, 12, 1), date(2026, 12, 31))


def test_no_periods_no_coverage():
    assert check_coverage([], date(2026, 12, 1), 10) == []


def test_priya_has_no_gaps(priya):
    _, periods, _, _ = priya(date(2026, 12, 20))
    [c] = check_coverage(periods, date(2026, 12, 20), 10)
    assert c.gaps == () and not c.stale
    assert c.last_day == date(2026, 12, 20)
