import uuid

import pytest
from sqlalchemy import delete, insert

from paisa_pilot.storage.install import install_id
from paisa_pilot.storage.schema import install

pytestmark = pytest.mark.integration


def test_install_id_is_stable(conn):
    conn.execute(delete(install))
    first = install_id(conn)
    assert install_id(conn) == first
    uuid.UUID(first)


def test_install_id_reuses_existing(conn):
    conn.execute(delete(install))
    known = "0f8fad5b-d9cb-469f-a165-70867728950e"
    conn.execute(insert(install).values(id=known))
    assert install_id(conn) == known
