"""The missing-statement check: days no statement covers, and accounts not updated lately."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta

from paisa_pilot.insights.data import Period

ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Gap:
    """Days (both ends included) between two statements of one account."""

    account: str
    start: date
    end: date


@dataclass(frozen=True)
class AccountCoverage:
    account: str
    first_day: date
    last_day: date
    gaps: tuple[Gap, ...]
    days_old: int
    stale: bool


def check_coverage(
    periods: Iterable[Period], today: date, stale_days: int
) -> list[AccountCoverage]:
    """Per account: first and last covered day, the gaps between, and whether it is stale."""
    by_account: dict[str, list[Period]] = defaultdict(list)
    for period in periods:
        by_account[period.account].append(period)

    result = []
    for account in sorted(by_account):
        ordered = sorted(by_account[account], key=lambda p: (p.start, p.end))
        gaps = []
        covered_to = ordered[0].end
        for period in ordered[1:]:
            if period.start > covered_to + ONE_DAY:
                gaps.append(Gap(account, covered_to + ONE_DAY, period.start - ONE_DAY))
            covered_to = max(covered_to, period.end)
        days_old = (today - covered_to).days
        result.append(
            AccountCoverage(
                account, ordered[0].start, covered_to, tuple(gaps), days_old, days_old > stale_days
            )
        )
    return result


def gaps_overlapping(coverage: Iterable[AccountCoverage], start: date, end: date) -> list[Gap]:
    """Every gap, in any account, that touches the days from start to end."""
    return [g for c in coverage for g in c.gaps if g.start <= end and g.end >= start]


def covers(c: AccountCoverage, start: date, end: date) -> bool:
    """True when the account's statements cover every day from start to end."""
    return c.first_day <= start and c.last_day >= end and not gaps_overlapping([c], start, end)
