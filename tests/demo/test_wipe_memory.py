from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.conversations import Turn, save_turn
from paisa_pilot.storage.facts import save_fact
from paisa_pilot.storage.schema import conversations, memory_facts

pytestmark = pytest.mark.integration


def test_wipe_clears_memory(conn):
    now = datetime.now(UTC)
    save_fact(conn, "u", "Rahul is my brother", "Rahul", now)
    save_turn(conn, "u", None, Turn("q", "a", "checked"), now)
    wipe(conn)
    for table in (memory_facts, conversations):
        assert conn.scalar(select(func.count()).select_from(table)) == 0
