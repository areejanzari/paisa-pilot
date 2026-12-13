from cryptography.fernet import Fernet
from pydantic import SecretStr

from paisa_pilot.cardbills import cli
from paisa_pilot.cardbills.mailbox import SCOPES
from paisa_pilot.config import Settings

REQUIRED = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}


def real_settings(tmp_path):
    client = tmp_path / "client.json"
    client.write_text("{}")
    return Settings(
        _env_file=None,
        paisa_token_key=SecretStr(Fernet.generate_key().decode()),
        gmail_client_file=client,
        **REQUIRED,
    )


class FakeCredentials:
    def __init__(self, scopes):
        self.granted_scopes = scopes

    def to_json(self):
        return '{"refresh_token": "r-1"}'


class FakeFlow:
    def __init__(self, scopes):
        self.scopes = scopes

    def run_local_server(self, port):
        return FakeCredentials(self.scopes)


def test_connect_refused_in_demo(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_mode", lambda: "demo")
    assert cli.connect_main() == 2
    assert "real setup" in capsys.readouterr().out


def test_sync_refused_in_demo(monkeypatch, capsys):
    monkeypatch.setattr(cli, "get_mode", lambda: "demo")
    assert cli.sync_main() == 2
    assert "reset-demo" in capsys.readouterr().out


def test_connect_needs_client_file(monkeypatch, capsys, tmp_path):
    settings = real_settings(tmp_path).model_copy(update={"gmail_client_file": None})
    monkeypatch.setattr(cli, "get_mode", lambda: "real")
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    assert cli.connect_main() == 1
    assert "GMAIL_CLIENT_FILE" in capsys.readouterr().out


def test_connect_refuses_extra_scopes(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(cli, "get_mode", lambda: "real")
    monkeypatch.setattr(cli, "get_settings", lambda: real_settings(tmp_path))
    greedy = [*SCOPES, "https://www.googleapis.com/auth/gmail.modify"]
    monkeypatch.setattr(cli, "make_flow", lambda path: FakeFlow(greedy))

    def no_database():
        raise AssertionError("nothing may be saved")

    monkeypatch.setattr(cli, "get_engine", no_database)
    assert cli.connect_main() == 1
    assert "nothing saved" in capsys.readouterr().out
