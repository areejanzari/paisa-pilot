"""The `setup-db` command: Docker's one-time step before the API starts."""

from collections.abc import Callable
from datetime import date, timedelta

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from paisa_pilot.config import get_mode
from paisa_pilot.db import get_engine
from paisa_pilot.storage.schema import statements


def run(
    migrate: Callable[[], None],
    mode: str,
    is_empty: Callable[[], bool],
    seed: Callable[[], None],
) -> str:
    migrate()
    if mode != "demo":
        return "real mode"
    if not is_empty():
        return "has data"
    seed()
    return "seeded"


def _migrate() -> None:
    command.upgrade(Config("alembic.ini"), "head")


def _is_empty() -> bool:
    with get_engine().connect() as conn:
        return conn.execute(select(statements.c.id).limit(1)).first() is None


def _seed() -> None:
    from paisa_pilot.demo.priya import generate
    from paisa_pilot.demo.seed import seed_demo

    data = generate(date.today() - timedelta(days=1), 42)
    with get_engine().begin() as conn:
        result = seed_demo(conn, data)
    print(f"seeded: {result.statements} statements, {result.transactions} transactions")


def main() -> int:
    outcome = run(_migrate, get_mode(), _is_empty, _seed)
    print(f"setup-db: {outcome}")
    return 0
