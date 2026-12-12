"""Short shop names per payee, from the model or the user. The user's names always win."""

import re
from typing import Literal

from sqlalchemy import Connection, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.storage.schema import payee_names

MAX_NAME = 40
PLACEHOLDERS = frozenset(
    {"unknown", "n/a", "na", "none", "null", "nil", "upi", "neft", "imps", "rtgs", "merchant"}
)


def clean_name(text: str | None) -> str | None:
    """A tidy name, or None if it looks like an id, a handle, a mask or a placeholder."""
    if text is None:
        return None
    name = re.sub(r"\s+", " ", text).strip()
    letters = {c for c in name.lower() if c.isalpha()}
    if (
        not letters
        or letters == {"x"}  # a masked value like XXXX
        or len(name) > MAX_NAME
        or any(c.isdigit() or c in "@*" for c in name)
        or name.lower() in PLACEHOLDERS
    ):
        return None
    return name


def save_name(conn: Connection, payee_key: str, name: str, source: Literal["llm", "user"]) -> bool:
    """Store a name. A model name never replaces the user's. True if a row was written."""
    statement = pg_insert(payee_names).values(payee_key=payee_key, name=name, source=source)
    update = {"name": name, "source": source, "updated_at": func.now()}
    if source == "llm":
        statement = statement.on_conflict_do_update(
            index_elements=["payee_key"], set_=update, where=payee_names.c.source == "llm"
        )
    else:
        statement = statement.on_conflict_do_update(index_elements=["payee_key"], set_=update)
    # RETURNING gives a row only when something was written (rowcount is not reliable here).
    return conn.execute(statement.returning(payee_names.c.payee_key)).first() is not None


def load_names(conn: Connection) -> dict[str, str]:
    return dict(conn.execute(select(payee_names.c.payee_key, payee_names.c.name)).all())
