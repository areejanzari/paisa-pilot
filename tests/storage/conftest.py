import pytest

from paisa_pilot.db import database_is_up, get_engine


@pytest.fixture
def conn():
    """A connection whose changes are rolled back after each test.

    Tests run against your local Postgres (docker compose up -d, alembic upgrade head)
    and leave no data behind.
    """
    engine = get_engine()
    if not database_is_up(engine):
        pytest.skip("Postgres is not running: docker compose up -d")
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()
