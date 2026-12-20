from contextlib import nullcontext

import pytest

from paisa_pilot import memory_cli
from paisa_pilot.demo.seed import wipe
from paisa_pilot.tracing import NO_TRACER

pytestmark = pytest.mark.integration


@pytest.fixture
def cli(monkeypatch, conn):
    wipe(conn)
    monkeypatch.setattr(memory_cli, "_db", lambda: nullcontext(conn))
    monkeypatch.setattr(memory_cli, "get_guard", lambda: None)
    monkeypatch.setattr(memory_cli, "get_tracer", lambda: NO_TRACER)
    return memory_cli.main


def test_memory_cli_add_list_delete(cli, capsys):
    assert cli(["add", "Rahul is my brother", "--subject", "Rahul"]) == 0
    assert "Saved." in capsys.readouterr().out
    assert cli(["list"]) == 0
    out = capsys.readouterr().out
    assert "Rahul: Rahul is my brother (last used " in out
    fact_id = out.split("]")[0].lstrip("[")
    assert cli(["delete", fact_id]) == 0
    assert cli(["delete", fact_id]) == 1
    assert cli(["add", "Asha is my wife", "--subject", "Asha"]) == 0
    capsys.readouterr()
    assert cli(["clear"]) == 0
    assert "1" in capsys.readouterr().out


def test_memory_cli_add_phone_exit_1(cli, capsys):
    assert cli(["add", "Rahul is on 9876543210", "--subject", "Rahul"]) == 1
    assert "Facts can't hold card, phone or account numbers." in capsys.readouterr().out
