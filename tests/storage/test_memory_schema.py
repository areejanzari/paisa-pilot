import pytest
from sqlalchemy import delete, func, insert, select

from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.schema import conversation_turns, conversations, memory_facts

pytestmark = pytest.mark.integration


def test_tables_exist_and_cascade(conn):
    wipe(conn)
    conn.execute(insert(conversations).values(id="c1", user_id="u1", last_at=func.now()))
    for n in (1, 2):
        conn.execute(
            insert(conversation_turns).values(
                conversation_id="c1", question=f"q{n}", answer=f"a{n}", status="checked"
            )
        )
    conn.execute(delete(conversations).where(conversations.c.id == "c1"))
    assert conn.scalar(select(func.count()).select_from(conversation_turns)) == 0


def test_fact_defaults(conn):
    wipe(conn)
    conn.execute(
        insert(memory_facts).values(
            user_id="u1",
            subject="Rahul",
            text="Rahul is my brother",
            created_at=func.now(),
            last_used_at=func.now(),
        )
    )
    assert conn.scalar(select(memory_facts.c.uses)) == 0
