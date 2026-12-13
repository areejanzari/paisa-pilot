"""Chat model tokens per day, for the daily token limit."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import Connection, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.storage.schema import chat_usage


@dataclass(frozen=True)
class DayUsage:
    day: date
    questions: int
    input_tokens: int
    output_tokens: int
    held_tokens: int


def usage_on(conn: Connection, day: date) -> DayUsage | None:
    row = conn.execute(select(chat_usage).where(chat_usage.c.day == day)).first()
    return None if row is None else DayUsage(*row)


def tokens_today(conn: Connection, day: date) -> int:
    """Tokens used that day, plus those held by questions still running."""
    usage = usage_on(conn, day)
    if usage is None:
        return 0
    return usage.input_tokens + usage.output_tokens + usage.held_tokens


def add_usage(conn: Connection, day: date, input_tokens: int, output_tokens: int) -> None:
    """Count one more question and add its tokens to the day's totals."""
    c = chat_usage.c
    insert = pg_insert(chat_usage).values(
        day=day, questions=1, input_tokens=input_tokens, output_tokens=output_tokens
    )
    conn.execute(
        insert.on_conflict_do_update(
            index_elements=["day"],
            set_={
                "questions": c.questions + 1,
                "input_tokens": c.input_tokens + input_tokens,
                "output_tokens": c.output_tokens + output_tokens,
            },
        )
    )


def reserve_question(conn: Connection, day: date, hold: int, limit: int) -> bool:
    """Count a question and hold `hold` tokens for it, in one statement, but only while the
    day's tokens are under `limit`. Questions arriving together each see the others' holds."""
    if limit <= 0:
        return False
    c = chat_usage.c
    insert = pg_insert(chat_usage).values(day=day, questions=1, held_tokens=hold)
    row = conn.execute(
        insert.on_conflict_do_update(
            index_elements=["day"],
            set_={"questions": c.questions + 1, "held_tokens": c.held_tokens + hold},
            where=c.input_tokens + c.output_tokens + c.held_tokens < limit,
        ).returning(c.day)
    ).first()
    return row is not None


def settle_question(
    conn: Connection, day: date, input_tokens: int, output_tokens: int, hold: int
) -> None:
    """Swap a finished question's hold for the tokens it really used."""
    c = chat_usage.c
    conn.execute(
        update(chat_usage)
        .where(c.day == day)
        .values(
            input_tokens=c.input_tokens + input_tokens,
            output_tokens=c.output_tokens + output_tokens,
            held_tokens=c.held_tokens - hold,
        )
    )
