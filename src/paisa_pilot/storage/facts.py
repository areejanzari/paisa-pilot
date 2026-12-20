import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import Connection, delete, func, insert, select, update

from paisa_pilot.mcp.masking import mask_text
from paisa_pilot.storage.schema import memory_facts

FACT_BUDGET = 30
FADE_DAYS = 365
HALF_LIFE_DAYS = 90
TEXT_MAX = 200
SUBJECT_MAX = 40


@dataclass(frozen=True)
class Fact:
    id: int
    subject: str
    text: str
    created_at: datetime
    last_used_at: datetime
    uses: int

    @property
    def told_on(self) -> date:
        """The day the user told it: when it was saved (a replacement gets a new day)."""
        return self.created_at.date()


@dataclass(frozen=True)
class Saved:
    fact: Fact
    forgotten: tuple[Fact, ...] = ()
    duplicate: bool = False


class FactError(ValueError):
    """A fact that can't be saved; the message is shown to the user."""


IDENTIFIER_REFUSAL = "Facts can't hold card, phone or account numbers."
# What masking leaves behind: 'XXXXXX3210', 'ra***@okaxis'.
HIDDEN = re.compile(r"X{4,}|\*\*\*@")


def clean_fact(text: str, subject: str) -> tuple[str, str]:
    """The fact and its subject on one line each, or FactError. Runs of spaces and line
    breaks become one space, so a fact can't add lines to the instructions. Amounts are
    allowed; anything masking would hide (phone, card, account, UPI, email) is refused."""
    text, subject = " ".join(text.split()), " ".join(subject.split())
    if any(unicodedata.category(ch) == "Cc" for ch in text + subject):
        raise FactError("Write the fact as plain text.")
    if not text or not subject:
        raise FactError("Write the fact and what it is about.")
    hidden = any(HIDDEN.search(x) or mask_text(x) != x for x in (text, subject))
    if hidden:
        raise FactError(IDENTIFIER_REFUSAL)
    if len(text) > TEXT_MAX:
        raise FactError("Keep a fact under 200 characters.")
    if len(subject) > SUBJECT_MAX:
        raise FactError("Keep the subject to one short name or word.")
    return text, subject


def score(fact: Fact, now: datetime) -> float:
    days = max((now - fact.last_used_at).total_seconds() / 86_400, 0.0)
    return 0.5 ** (days / HALF_LIFE_DAYS) + 0.25 * math.log2(1 + fact.uses)


def _mine(user_id: str):
    return memory_facts.c.user_id == user_id


def _facts(conn: Connection, user_id: str) -> list[Fact]:
    rows = conn.execute(
        select(
            memory_facts.c.id,
            memory_facts.c.subject,
            memory_facts.c.text,
            memory_facts.c.created_at,
            memory_facts.c.last_used_at,
            memory_facts.c.uses,
        )
        .where(_mine(user_id))
        .order_by(memory_facts.c.id)
    )
    return [Fact(*row) for row in rows]


def _use(conn: Connection, ids: list[int], now: datetime) -> None:
    conn.execute(
        update(memory_facts)
        .where(memory_facts.c.id.in_(ids))
        .values(uses=memory_facts.c.uses + 1, last_used_at=now)
    )


def load_facts(conn: Connection, user_id: str, now: datetime) -> tuple[list[Fact], int]:
    """This user's facts by id, after fading out those unused for FADE_DAYS; and how many
    faded."""
    faded = conn.execute(
        delete(memory_facts).where(
            _mine(user_id), memory_facts.c.last_used_at < now - timedelta(days=FADE_DAYS)
        )
    ).rowcount
    return _facts(conn, user_id), faded


def save_fact(
    conn: Connection,
    user_id: str,
    text: str,
    subject: str,
    now: datetime,
    replaces: int | None = None,
) -> Saved:
    """Save a fact the user said yes to. A copy of a saved fact counts as a use of it. Past
    FACT_BUDGET, the lowest-scoring other facts are forgotten (returned, never shown)."""
    text, subject = clean_fact(text, subject)
    same = conn.scalar(
        select(memory_facts.c.id).where(
            _mine(user_id),
            func.lower(memory_facts.c.subject) == subject.lower(),
            func.lower(memory_facts.c.text) == text.lower(),
        )
    )
    if same is not None:
        _use(conn, [same], now)
        return Saved(next(f for f in _facts(conn, user_id) if f.id == same), duplicate=True)
    if replaces is not None:
        conn.execute(delete(memory_facts).where(_mine(user_id), memory_facts.c.id == replaces))
    new_id = conn.scalar(
        insert(memory_facts)
        .values(
            user_id=user_id,
            subject=subject,
            text=text,
            created_at=now,
            last_used_at=now,
            uses=0,
        )
        .returning(memory_facts.c.id)
    )
    facts = _facts(conn, user_id)
    others = sorted((f for f in facts if f.id != new_id), key=lambda f: (score(f, now), f.id))
    forgotten = tuple(others[: max(len(facts) - FACT_BUDGET, 0)])
    if forgotten:
        conn.execute(delete(memory_facts).where(memory_facts.c.id.in_([f.id for f in forgotten])))
    return Saved(next(f for f in facts if f.id == new_id), forgotten)


def mark_used(conn: Connection, user_id: str, texts: list[str], now: datetime) -> int:
    """Count a use of each fact whose subject appears as a whole word in any of the texts."""
    joined = "\n".join(texts)
    used = [
        f.id
        for f in _facts(conn, user_id)
        if re.search(rf"(?<!\w){re.escape(f.subject)}(?!\w)", joined, re.IGNORECASE)
    ]
    if used:
        _use(conn, used, now)
    return len(used)


def restore_fact(
    conn: Connection, user_id: str, text: str, subject: str, told_on: date, now: datetime
) -> Fact:
    """Put back a fact an undo removed, with the day it was first told."""
    text, subject = clean_fact(text, subject)
    told = datetime.combine(told_on, time(), UTC)
    new_id = conn.scalar(
        insert(memory_facts)
        .values(
            user_id=user_id, subject=subject, text=text, created_at=told, last_used_at=now, uses=0
        )
        .returning(memory_facts.c.id)
    )
    return next(f for f in _facts(conn, user_id) if f.id == new_id)


def delete_fact(conn: Connection, user_id: str, fact_id: int) -> bool:
    gone = conn.execute(delete(memory_facts).where(_mine(user_id), memory_facts.c.id == fact_id))
    return gone.rowcount > 0


def clear_facts(conn: Connection, user_id: str) -> int:
    return conn.execute(delete(memory_facts).where(_mine(user_id))).rowcount
