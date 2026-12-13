"""The install's anonymous id: the user id in traces, never a name or email."""

import uuid

from sqlalchemy import Connection, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.storage.schema import install


def install_id(conn: Connection) -> str:
    """This install's id, made on first use. The table holds at most one row."""
    conn.execute(
        pg_insert(install)
        .values(id=str(uuid.uuid4()))
        .on_conflict_do_nothing(index_elements=[install.c.singleton])
    )
    return conn.execute(select(install.c.id)).scalar_one()
