"""Load Priya into the database, and wipe it for a fresh demo.

Seeding goes through the real importer: each statement is drawn as a PDF and imported like
an upload, so the demo runs the same parser, checks and duplicate detection as real data.
"""

from dataclasses import dataclass

from sqlalchemy import Connection, bindparam, delete, update

from paisa_pilot.categoriser import UNNAMED, payee_key
from paisa_pilot.demo.pdf import render_statement
from paisa_pilot.demo.priya import DemoData
from paisa_pilot.importer import import_statement
from paisa_pilot.parsers.bank.statement import Status
from paisa_pilot.storage.payees import clean_name, save_name
from paisa_pilot.storage.preferences import save_settings, set_budget
from paisa_pilot.storage.repository import with_occurrence
from paisa_pilot.storage.schema import metadata, transactions


@dataclass(frozen=True)
class SeedResult:
    statements: int
    transactions: int


def wipe(conn: Connection) -> None:
    """Delete every row of every table, including any uploaded statement.

    Children before parents. Tables added later are covered without changing this.
    """
    for table in reversed(metadata.sorted_tables):
        conn.execute(delete(table))


def _identity(t) -> tuple:
    return (t.txn_date, t.direction, t.amount_paise, t.narration, t.balance_paise)


def seed_demo(conn: Connection, data: DemoData) -> SeedResult:
    """Import every statement, give each row its category, save settings and budgets."""
    labels = []
    inserted = 0
    for st in data.statements:
        result, saved = import_statement(conn, render_statement(st), data.account)
        if result.status is not Status.VERIFIED:
            raise RuntimeError(f"demo statement {st.period_start} did not verify")
        if [_identity(t) for t in result.transactions] != [_identity(t) for t in st.transactions]:
            raise RuntimeError(f"demo statement {st.period_start} was read back differently")
        inserted += saved.inserted
        for (parsed, occurrence), made in zip(
            with_occurrence(result.transactions), st.transactions, strict=True
        ):
            labels.append(
                {
                    "b_date": parsed.txn_date,
                    "b_direction": parsed.direction.value,
                    "b_amount": parsed.amount_paise,
                    "b_narration": parsed.narration,
                    "b_occurrence": occurrence,
                    "b_category": made.category.value,
                }
            )

    # Stored as automatic labels: the owner's corrections still win, and a new upload
    # reuses them for the same payee.
    c = transactions.c
    conn.execute(
        update(transactions)
        .where(
            c.account == data.account,
            c.txn_date == bindparam("b_date"),
            c.direction == bindparam("b_direction"),
            c.amount_paise == bindparam("b_amount"),
            c.narration == bindparam("b_narration"),
            c.occurrence == bindparam("b_occurrence"),
        )
        .values(category=bindparam("b_category"), category_source="llm"),
        labels,
    )
    # Shop names, as the model would give them: the narration's last part, when it is a name.
    for st in data.statements:
        for t in st.transactions:
            if t.category in UNNAMED:
                continue
            name = clean_name(t.narration.rsplit("/", 1)[-1])
            if name is not None:
                save_name(conn, payee_key(t.narration, t.direction.value), name, "llm")
    save_settings(conn, data.settings)
    for category, limit_paise in data.budgets.items():
        set_budget(conn, category, limit_paise)
    return SeedResult(statements=len(data.statements), transactions=inserted)


def reset_demo(conn: Connection, data: DemoData) -> SeedResult:
    """Wipe everything, then seed Priya again, on the caller's connection."""
    wipe(conn)
    return seed_demo(conn, data)
