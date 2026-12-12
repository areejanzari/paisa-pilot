"""Row builders and Priya's generated data, for insights tests that need no database."""

from datetime import date
from itertools import count

import pytest

from paisa_pilot.demo.priya import generate
from paisa_pilot.insights.data import Period, Txn

_ids = count(1)


def make_txn(
    day: date,
    rupees: float,
    category: str | None,
    *,
    narration: str = "UPI/DR/1/SHOP",
    account: str = "a",
    direction: str = "debit",
) -> Txn:
    return Txn(next(_ids), account, day, direction, round(rupees * 100), narration, category)


def priya_data(end: date):
    data = generate(end)
    txns, periods = [], []
    for statement in data.statements:
        periods.append(Period(data.account, statement.period_start, statement.period_end))
        for t in statement.transactions:
            txns.append(
                Txn(
                    len(txns) + 1,
                    data.account,
                    t.txn_date,
                    str(t.direction),
                    t.amount_paise,
                    t.narration,
                    str(t.category),
                )
            )
    return txns, periods, data.settings, data.budgets


@pytest.fixture
def priya():
    """priya(end) -> (txns, periods, settings, budgets) from the demo generator."""
    return priya_data


@pytest.fixture
def txn():
    """txn(day, rupees, category, narration=..., account=..., direction=...) -> Txn."""
    return make_txn
