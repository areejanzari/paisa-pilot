from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.conversations import (
    TURNS_KEPT,
    Turn,
    latest_conversation,
    load_turns,
    save_turn,
)
from paisa_pilot.storage.schema import conversation_turns, conversations

pytestmark = pytest.mark.integration
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
U = "user-1"


def turn(n: int) -> Turn:
    return Turn(f"question {n}", f"answer {n}", "checked")


def test_new_conversation_gets_id(conn):
    wipe(conn)
    cid = save_turn(conn, U, None, turn(1), NOW)
    assert len(cid) == 36
    assert load_turns(conn, U, cid, NOW) == (cid, [turn(1)])


def test_keeps_last_four(conn):
    wipe(conn)
    cid = save_turn(conn, U, None, turn(1), NOW)
    for n in range(2, 7):
        assert save_turn(conn, U, cid, turn(n), NOW + timedelta(minutes=n)) == cid
    _, turns = load_turns(conn, U, cid, NOW + timedelta(minutes=7))
    assert TURNS_KEPT == 4 and turns == [turn(n) for n in range(3, 7)]
    assert conn.scalar(select(func.count()).select_from(conversation_turns)) == 4


def test_idle_conversation_expires(conn):
    wipe(conn)
    cid = save_turn(conn, U, None, turn(1), NOW)
    assert load_turns(conn, U, cid, NOW + timedelta(hours=25)) == (None, [])
    assert conn.scalar(select(func.count()).select_from(conversations)) == 0


def test_unknown_or_other_users_id(conn):
    wipe(conn)
    cid = save_turn(conn, "user-2", None, turn(1), NOW)
    assert load_turns(conn, U, cid, NOW) == (None, [])
    assert load_turns(conn, U, "not-a-conversation", NOW) == (None, [])
    assert load_turns(conn, U, None, NOW) == (None, [])


def test_saving_to_unknown_id_starts_new(conn):
    wipe(conn)
    cid = save_turn(conn, U, "made-up", turn(1), NOW)
    assert cid != "made-up" and load_turns(conn, U, cid, NOW) == (cid, [turn(1)])


def test_quoted_dates_round_trip(conn):
    wipe(conn)
    saved = Turn("q", "Rent was paid on 3 Dec.", "checked", (date(2026, 12, 3),))
    cid = save_turn(conn, U, None, saved, NOW)
    assert load_turns(conn, U, cid, NOW)[1] == [saved]


def test_latest_conversation(conn):
    wipe(conn)
    save_turn(conn, U, None, turn(1), NOW)
    newer = save_turn(conn, U, None, turn(2), NOW + timedelta(minutes=5))
    save_turn(conn, "user-2", None, turn(3), NOW + timedelta(minutes=9))
    assert latest_conversation(conn, U, NOW + timedelta(minutes=10)) == newer
    assert latest_conversation(conn, U, NOW + timedelta(hours=30)) is None
