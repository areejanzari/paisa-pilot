import contextlib
import sys

import pytest

from paisa_pilot.demo import cli
from paisa_pilot.demo.cli import main, reset_main
from paisa_pilot.importer import import_statement


class OnConnection:
    """Stands in for the engine: begin() hands out the test's rolled-back connection."""

    def __init__(self, conn) -> None:
        self.conn = conn

    def begin(self):
        return contextlib.nullcontext(self.conn)


def test_pdfs_writes_one_file_per_statement(tmp_path, capsys):
    assert main(["pdfs", "--out", str(tmp_path), "--end", "2026-12-20"]) == 0

    files = sorted(p.name for p in tmp_path.glob("*.pdf"))
    assert len(files) == 12
    assert files[0] == "priya-savings-2026-01.pdf"
    assert files[-1] == "priya-savings-2026-12.pdf"
    assert "wrote 12 PDFs" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["seed", "reset"])
def test_refuses_outside_demo_mode_without_touching_the_database(command, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_mode", lambda: "real")
    monkeypatch.setattr(cli, "get_engine", lambda: pytest.fail("database was touched"))

    assert main([command]) == 2
    assert "refused" in capsys.readouterr().out


def test_bad_end_date_is_an_argument_error():
    with pytest.raises(SystemExit):
        main(["pdfs", "--end", "20-12-2026"])


def test_reset_demo_alias_runs_reset(monkeypatch):
    seen = []
    monkeypatch.setattr(sys, "argv", ["reset-demo", "--seed", "3"])
    monkeypatch.setattr(cli, "main", lambda argv: seen.append(argv) or 0)

    assert reset_main() == 0
    assert seen == [["reset", "--seed", "3"]]


@pytest.mark.integration
def test_seed_refuses_when_data_exists(conn, monkeypatch, statement_pdf, capsys):
    import_statement(conn, statement_pdf(), "owner-real")
    monkeypatch.setattr(cli, "get_mode", lambda: "demo")
    monkeypatch.setattr(cli, "get_engine", lambda: OnConnection(conn))

    assert main(["seed", "--end", "2026-12-20"]) == 1
    assert "use reset" in capsys.readouterr().out


@pytest.mark.integration
def test_reset_seeds_in_demo_mode_and_prints_counts_only(conn, monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_mode", lambda: "demo")
    monkeypatch.setattr(cli, "get_engine", lambda: OnConnection(conn))

    assert main(["reset", "--end", "2026-12-20"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("seeded: 12 statements, ")
    assert "₹" not in out and "." not in out.split("seeded:")[1]
