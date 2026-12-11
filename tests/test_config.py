import pytest
from pydantic import ValidationError

from paisa_pilot.config import Settings

REQUIRED = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}


def test_mode_defaults_to_real(monkeypatch):
    monkeypatch.delenv("PAISA_MODE", raising=False)

    assert Settings(_env_file=None, **REQUIRED).paisa_mode == "real"


def test_demo_mode_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("PAISA_MODE", "demo")

    assert Settings(_env_file=None, **REQUIRED).paisa_mode == "demo"


def test_unknown_mode_is_refused(monkeypatch):
    monkeypatch.setenv("PAISA_MODE", "prod")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, **REQUIRED)
