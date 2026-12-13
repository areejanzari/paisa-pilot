from datetime import UTC, datetime

import pytest
from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr
from sqlalchemy import select

from paisa_pilot.config import Settings
from paisa_pilot.demo.seed import wipe
from paisa_pilot.storage.schema import oauth_tokens
from paisa_pilot.storage.tokens import (
    MissingKey,
    TokenCipher,
    get_cipher,
    last_synced,
    load_token,
    mark_reconnect,
    mark_synced,
    save_token,
)

REQUIRED = {"postgres_user": "u", "postgres_password": "p", "postgres_db": "d"}
NOW = datetime(2026, 12, 13, 9, 0, tzinfo=UTC)


def test_cipher_round_trip_and_wrong_key():
    cipher = TokenCipher(Fernet.generate_key())
    sealed = cipher.encrypt(b"secret")
    assert sealed != b"secret"
    assert cipher.decrypt(sealed) == b"secret"
    with pytest.raises(InvalidToken):
        TokenCipher(Fernet.generate_key()).decrypt(sealed)


def test_missing_key(monkeypatch):
    monkeypatch.delenv("PAISA_TOKEN_KEY", raising=False)
    with pytest.raises(MissingKey, match="PAISA_TOKEN_KEY"):
        get_cipher(Settings(_env_file=None, **REQUIRED))


def test_key_from_settings():
    key = Fernet.generate_key().decode()
    settings = Settings(_env_file=None, paisa_token_key=SecretStr(key), **REQUIRED)
    assert get_cipher(settings).decrypt(TokenCipher(key).encrypt(b"x")) == b"x"


def test_bad_key_is_missing_key():
    settings = Settings(_env_file=None, paisa_token_key=SecretStr("not-a-key"), **REQUIRED)
    with pytest.raises(MissingKey):
        get_cipher(settings)


@pytest.mark.integration
def test_token_is_stored_encrypted(conn):
    wipe(conn)
    cipher = TokenCipher(Fernet.generate_key())
    assert load_token(conn, cipher) is None
    save_token(conn, {"refresh_token": "r-123"}, cipher, NOW)
    blob = conn.execute(select(oauth_tokens.c.token_blob)).scalar_one()
    assert b"r-123" not in blob
    token = load_token(conn, cipher)
    assert token.info == {"refresh_token": "r-123"}
    assert (token.connected_at, token.last_synced_at, token.needs_reconnect) == (NOW, None, False)

    mark_reconnect(conn)
    assert load_token(conn, cipher).needs_reconnect is True
    save_token(conn, {"refresh_token": "r-456"}, cipher, NOW)
    assert load_token(conn, cipher).needs_reconnect is False


@pytest.mark.integration
def test_sync_time_and_refreshed_info(conn):
    wipe(conn)
    cipher = TokenCipher(Fernet.generate_key())
    assert last_synced(conn) is None
    save_token(conn, {"refresh_token": "r-123"}, cipher, NOW)
    mark_synced(conn, NOW)
    assert last_synced(conn) == NOW
    save_token(conn, {"refresh_token": "r-789"}, cipher, NOW)  # reconnecting keeps the sync time
    assert last_synced(conn) == NOW
    assert load_token(conn, cipher).info == {"refresh_token": "r-789"}
