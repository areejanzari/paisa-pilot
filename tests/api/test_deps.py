from contextlib import contextmanager
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from paisa_pilot.api import create_app, deps


class CommitFails:
    """An engine whose transaction fails when it is saved at the end."""

    @contextmanager
    def begin(self):
        yield MagicMock()
        raise RuntimeError("commit failed")


def test_a_failed_save_is_not_reported_as_success(monkeypatch):
    monkeypatch.setattr(deps, "get_engine", lambda: CommitFails())
    client = TestClient(create_app("real"), raise_server_exceptions=False)

    response = client.put("/budgets/food", json={"monthly_limit_rupees": "100"})

    assert response.status_code == 500
