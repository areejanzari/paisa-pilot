"""Import a bank statement PDF into the database."""

import argparse
import getpass
import re
from pathlib import Path

from sqlalchemy import Connection

from paisa_pilot.db import get_engine
from paisa_pilot.parsers.bank.reader import NoTextLayer, StatementLocked, read_words
from paisa_pilot.parsers.bank.statement import StatementResult, parse_statement
from paisa_pilot.storage.repository import (
    SaveResult,
    StatementRejected,
    content_sha256,
    save_statement,
)

ACCOUNT_LABEL = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def account_label(text: str) -> str:
    """A short lowercase label like 'jio-savings'.

    Duplicate detection compares labels, so one account must always get the same label:
    'Jio-Savings' and 'jio-savings' become the same, and spaces or underscores are refused.
    """
    label = text.strip().lower()
    if not ACCOUNT_LABEL.match(label):
        raise argparse.ArgumentTypeError("use letters, digits and dashes, e.g. jio-savings")
    return label


def import_statement(
    conn: Connection, source: Path | bytes, account: str, password: str | None = None
) -> tuple[StatementResult, SaveResult]:
    """Parse a statement PDF (a file, or its bytes) and save it, on the caller's connection."""
    content = source if isinstance(source, bytes) else source.read_bytes()
    result = parse_statement(read_words(content, password))
    saved = save_statement(conn, account, content_sha256(content), result)
    return result, saved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import a bank statement PDF into the database.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument(
        "--account", type=account_label, required=True, help="your label, e.g. jio-savings"
    )
    parser.add_argument("--password", action="store_true", help="ask for the PDF password")
    args = parser.parse_args(argv)

    # Asked for, never passed on the command line, so it stays out of shell history.
    password = getpass.getpass("PDF password: ") if args.password else None
    try:
        # One database transaction: the statement and its transactions are saved together,
        # or not at all.
        with get_engine().begin() as conn:
            result, saved = import_statement(conn, args.pdf, args.account, password)
    except (StatementLocked, NoTextLayer) as error:
        print(f"cannot read: {error}")
        return 2
    except StatementRejected as error:
        print(f"not saved: {error}")
        return 1

    print(f"status: {result.status}")
    if saved.already_imported:
        print("this file was already imported; nothing new saved")
    else:
        print(f"saved: {saved.inserted} new transaction(s), {saved.skipped} already stored")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
