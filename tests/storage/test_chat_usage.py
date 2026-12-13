from datetime import date

import pytest

from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.chat_usage import (
    add_usage,
    reserve_question,
    settle_question,
    tokens_today,
    usage_on,
)

DAY = date(2026, 12, 13)
pytestmark = pytest.mark.integration


def test_add_usage_accumulates(conn):
    wipe(conn)
    add_usage(conn, DAY, 1000, 100)
    add_usage(conn, DAY, 500, 50)
    row = usage_on(conn, DAY)
    assert (row.questions, row.input_tokens, row.output_tokens, row.held_tokens) == (
        2,
        1500,
        150,
        0,
    )
    assert tokens_today(conn, DAY) == 1650
    assert tokens_today(conn, date(2026, 12, 14)) == 0
    assert usage_on(conn, date(2026, 12, 14)) is None


def test_hold_counts_until_settled(conn):
    wipe(conn)
    assert reserve_question(conn, DAY, hold=10_000, limit=100_000)
    assert tokens_today(conn, DAY) == 10_000
    settle_question(conn, DAY, 3000, 200, hold=10_000)
    row = usage_on(conn, DAY)
    assert (row.questions, row.input_tokens, row.output_tokens, row.held_tokens) == (
        1,
        3000,
        200,
        0,
    )
    assert tokens_today(conn, DAY) == 3200


def test_limit_counts_tokens_sent_and_received_together(conn):
    wipe(conn)
    add_usage(conn, DAY, 50_000, 49_999)  # 1 token left
    assert reserve_question(conn, DAY, hold=10_000, limit=100_000)
    assert not reserve_question(conn, DAY, hold=10_000, limit=100_000)
    assert usage_on(conn, DAY).questions == 2  # a refused question isn't counted


def test_zero_limit_refuses(conn):
    wipe(conn)
    assert not reserve_question(conn, DAY, hold=10_000, limit=0)
    assert usage_on(conn, DAY) is None
