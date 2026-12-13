from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from paisa_pilot.api import create_app
from paisa_pilot.api.deps import (
    get_chat_model,
    get_classifier,
    get_conn,
    get_usage_tx,
    get_writer,
)
from paisa_pilot.categoriser import Category


@pytest.fixture
def client(conn):
    """The real-mode app on the test's rolled-back connection."""
    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_classifier] = lambda: None  # as if OpenAI is not set up
    app.dependency_overrides[get_writer] = lambda: None
    app.dependency_overrides[get_chat_model] = lambda: None  # never the real OpenAI
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(conn)
    with TestClient(app) as test_client:
        yield test_client


def label_everything_unknown(items):
    return {item.id: Category.UNKNOWN for item in items}


@pytest.fixture
def client_with_model(conn):
    """Like client, with a stand-in model that labels every payee 'unknown'."""
    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_classifier] = lambda: label_everything_unknown
    app.dependency_overrides[get_writer] = lambda: None
    app.dependency_overrides[get_chat_model] = lambda: None  # never the real OpenAI
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(conn)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def unit_client():
    """The app on a fake connection, for requests refused before the database is used."""
    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: MagicMock()
    app.dependency_overrides[get_classifier] = lambda: None
    app.dependency_overrides[get_writer] = lambda: None
    app.dependency_overrides[get_chat_model] = lambda: None  # never the real OpenAI
    app.dependency_overrides[get_usage_tx] = lambda: lambda: nullcontext(MagicMock())
    with TestClient(app) as test_client:
        yield test_client
