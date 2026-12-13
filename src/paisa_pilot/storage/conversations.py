import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Connection, delete, insert, select, update

from paisa_pilot.storage.schema import conversation_turns, conversations

TURNS_KEPT = 4
IDLE_HOURS = 24


@dataclass(frozen=True)
class Turn:
    question: str
    answer: str
    status: str
    quoted_dates: tuple[date, ...] = ()  # the source dates a checked answer quoted


def expire(conn: Connection, now: datetime) -> int:
    """Delete conversations idle for IDLE_HOURS (their turns go with them)."""
    cutoff = now - timedelta(hours=IDLE_HOURS)
    return conn.execute(delete(conversations).where(conversations.c.last_at < cutoff)).rowcount


def _active(conn: Connection, user_id: str, conversation_id: str | None) -> bool:
    if conversation_id is None:
        return False
    found = conn.scalar(
        select(conversations.c.id).where(
            conversations.c.id == conversation_id, conversations.c.user_id == user_id
        )
    )
    return found is not None


def load_turns(
    conn: Connection, user_id: str, conversation_id: str | None, now: datetime
) -> tuple[str | None, list[Turn]]:
    """The conversation's id and turns, oldest first; (None, []) when it is unknown,
    expired or someone else's."""
    expire(conn, now)
    if not _active(conn, user_id, conversation_id):
        return None, []
    rows = conn.execute(
        select(
            conversation_turns.c.question,
            conversation_turns.c.answer,
            conversation_turns.c.status,
            conversation_turns.c.quoted_dates,
        )
        .where(conversation_turns.c.conversation_id == conversation_id)
        .order_by(conversation_turns.c.id)
    )
    turns = [
        Turn(q, a, s, tuple(date.fromisoformat(d) for d in dates.split()))
        for q, a, s, dates in rows
    ]
    return conversation_id, turns


def save_turn(
    conn: Connection, user_id: str, conversation_id: str | None, turn: Turn, now: datetime
) -> str:
    """Add a turn and keep only the newest TURNS_KEPT. An unknown or missing id starts a
    new conversation. Returns the conversation's id."""
    if not _active(conn, user_id, conversation_id):
        conversation_id = str(uuid.uuid4())
        conn.execute(insert(conversations).values(id=conversation_id, user_id=user_id, last_at=now))
    else:
        conn.execute(
            update(conversations).where(conversations.c.id == conversation_id).values(last_at=now)
        )
    conn.execute(
        insert(conversation_turns).values(
            conversation_id=conversation_id,
            question=turn.question,
            answer=turn.answer,
            status=turn.status,
            quoted_dates=" ".join(d.isoformat() for d in turn.quoted_dates),
            created_at=now,
        )
    )
    newest = (
        select(conversation_turns.c.id)
        .where(conversation_turns.c.conversation_id == conversation_id)
        .order_by(conversation_turns.c.id.desc())
        .limit(TURNS_KEPT)
    )
    conn.execute(
        delete(conversation_turns).where(
            conversation_turns.c.conversation_id == conversation_id,
            conversation_turns.c.id.not_in(newest.scalar_subquery()),
        )
    )
    return conversation_id


def latest_conversation(conn: Connection, user_id: str, now: datetime) -> str | None:
    """The user's most recent conversation that hasn't expired."""
    expire(conn, now)
    return conn.scalar(
        select(conversations.c.id)
        .where(conversations.c.user_id == user_id)
        .order_by(conversations.c.last_at.desc())
        .limit(1)
    )
