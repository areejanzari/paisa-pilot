"""Check how well a bank statement PDF parses, without printing any amounts."""

import argparse
import getpass
import re
from pathlib import Path

from paisa_pilot.parsers.bank.reader import NoTextLayer, StatementLocked, read_words
from paisa_pilot.parsers.bank.statement import Status, parse_statement

DESCRIPTION = "Check how well a bank statement PDF parses, without printing any amounts."


def mask(text: str) -> str:
    """Hide every digit, so amounts and balances never reach the terminal."""
    return re.sub(r"\d", "#", text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--password", action="store_true", help="ask for the PDF password")
    args = parser.parse_args(argv)

    # Asked for, never passed on the command line, so it stays out of shell history.
    password = getpass.getpass("PDF password: ") if args.password else None
    try:
        words = read_words(args.pdf, password)
    except (StatementLocked, NoTextLayer) as error:
        print(f"cannot read: {error}")
        return 2

    result = parse_statement(words)
    print(f"status: {result.status}")
    if result.reason:
        print(f"reason: {mask(result.reason)}")
    print(f"transactions: {len(result.transactions)}")
    for check in result.checks:
        print(f"  {'PASS' if check.passed else 'FAIL'}  {check.name}")
    for problem in result.problems:
        print(f"  row {problem.row}: {mask(problem.reason)}")
    for note in result.notes:
        print(f"  note: {mask(note)}")
    return 1 if result.status is Status.FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
