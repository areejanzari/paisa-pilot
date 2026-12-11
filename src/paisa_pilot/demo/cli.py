"""Demo commands: write Priya's statement PDFs, seed her into an empty database, or reset.

python -m paisa_pilot.demo pdfs [--out DIR]   any mode; never touches the database
python -m paisa_pilot.demo seed               demo mode only; database must be empty
python -m paisa_pilot.demo reset              demo mode only; wipes everything first
uv run reset-demo                             the same as reset
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from paisa_pilot.config import get_mode
from paisa_pilot.db import get_engine
from paisa_pilot.demo.pdf import render_statement
from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import SeedResult, reset_demo, seed_demo
from paisa_pilot.storage.schema import statements


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Priya, the demo's invented person.")
    commands = parser.add_subparsers(dest="command", required=True)
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--end",
        type=date.fromisoformat,
        default=date.today() - timedelta(days=1),
        help="last day of data, YYYY-MM-DD (default: yesterday)",
    )
    shared.add_argument("--seed", type=int, default=42, help="same seed, same Priya")
    pdfs = commands.add_parser("pdfs", parents=[shared], help="write the statement PDFs")
    pdfs.add_argument("--out", type=Path, default=Path("demo-statements"))
    commands.add_parser("seed", parents=[shared], help="load Priya into an empty database")
    commands.add_parser("reset", parents=[shared], help="wipe everything and load Priya again")
    return parser


def _report(result: SeedResult) -> None:
    print(f"seeded: {result.statements} statements, {result.transactions} transactions")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    data = generate(args.end, args.seed)

    if args.command == "pdfs":
        args.out.mkdir(parents=True, exist_ok=True)
        for st in data.statements:
            name = f"{data.account}-{st.period_start:%Y-%m}.pdf"
            (args.out / name).write_bytes(render_statement(st))
        print(f"wrote {len(data.statements)} PDFs to {args.out}")
        return 0

    # Checked before any database call: on the owner's laptop this would wipe real data.
    if get_mode() != "demo":
        print("refused: PAISA_MODE is not demo; this would wipe real data")
        return 2

    # One database transaction: if anything fails, the old data stays as it was.
    with get_engine().begin() as conn:
        if args.command == "seed":
            if conn.execute(select(statements.c.id).limit(1)).first() is not None:
                print("the database already has data; use reset")
                return 1
            _report(seed_demo(conn, data))
        else:
            _report(reset_demo(conn, data))
    return 0


def reset_main() -> int:
    """The `reset-demo` command."""
    return main(["reset", *sys.argv[1:]])
