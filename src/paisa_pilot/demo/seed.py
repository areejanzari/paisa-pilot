from dataclasses import dataclass
from datetime import datetime, time

from sqlalchemy import Connection, bindparam, delete, select, update

from paisa_pilot.cardbills.email import IST
from paisa_pilot.cardbills.mailbox import ListMailbox
from paisa_pilot.cardbills.reader import ISSUERS
from paisa_pilot.cardbills.sync import sync_bills
from paisa_pilot.categoriser import UNNAMED, payee_key
from paisa_pilot.demo.emails import bill_emails
from paisa_pilot.demo.pdf import render_statement
from paisa_pilot.demo.priya import DemoData, DemoIou
from paisa_pilot.importer import import_statement
from paisa_pilot.parsers.bank.statement import Status
from paisa_pilot.storage.cards import add_card
from paisa_pilot.storage.ious import add_iou, add_repayment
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
    for marked in data.ious:
        _mark(conn, data.account, marked)
    _read_bills(conn, data)
    save_settings(conn, data.settings)
    for category, limit_paise in data.budgets.items():
        set_budget(conn, category, limit_paise)
    return SeedResult(statements=len(data.statements), transactions=inserted)


def _person_transfer(conn: Connection, account: str, day, direction: str) -> tuple[int, int]:
    c = transactions.c
    return conn.execute(
        select(c.id, c.amount_paise).where(
            c.account == account,
            c.txn_date == day,
            c.direction == direction,
            c.category == "person_transfer",
        )
    ).one()


def _mark(conn: Connection, account: str, marked: DemoIou) -> None:
    debit_id, _ = _person_transfer(conn, account, marked.lent_on, "debit")
    iou = add_iou(
        conn,
        txn_id=debit_id,
        kind=marked.kind,
        owed_paise=marked.owed_paise,
        person=marked.person,
        note=None,
    )
    for day in marked.confirmed:
        credit_id, paise = _person_transfer(conn, account, day, "credit")
        add_repayment(conn, iou.id, credit_id, paise)


def _read_bills(conn: Connection, data: DemoData) -> None:
    """Set up Priya's cards, then read her bill emails through the same sync as real mail."""
    for card in data.cards:
        add_card(
            conn,
            label=card.label,
            issuer=card.issuer,
            last4=card.last4,
            senders=[card.sender],
            payee_match=ISSUERS[card.issuer].payee_match,
        )
    first = datetime.combine(data.statements[0].period_start, time(), IST)
    end = datetime.combine(data.statements[-1].period_end, time(23, 59), IST)
    # last_synced = the first statement's start, so every bill is in range, not only 90 days.
    sync_bills(conn, ListMailbox(bill_emails(data)), end, first)


def reset_demo(conn: Connection, data: DemoData) -> SeedResult:
    """Wipe everything, then seed Priya again, on the caller's connection."""
    wipe(conn)
    return seed_demo(conn, data)
