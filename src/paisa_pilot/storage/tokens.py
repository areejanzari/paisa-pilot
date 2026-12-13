"""The Gmail grant, stored encrypted with PAISA_TOKEN_KEY from .env (real setup only)."""

import binascii
import json
from dataclasses import dataclass
from datetime import datetime

from cryptography.fernet import Fernet
from sqlalchemy import Connection, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from paisa_pilot.config import Settings, get_settings
from paisa_pilot.storage.schema import oauth_tokens

GOOGLE = "google"


class MissingKey(Exception):
    """PAISA_TOKEN_KEY is not set in .env, or is not a valid key."""


class TokenCipher:
    def __init__(self, key: bytes | str) -> None:
        self._fernet = Fernet(key)

    def encrypt(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data)

    def decrypt(self, data: bytes) -> bytes:
        return self._fernet.decrypt(data)


def get_cipher(settings: Settings | None = None) -> TokenCipher:
    settings = settings or get_settings()
    if settings.paisa_token_key is None:
        raise MissingKey("set PAISA_TOKEN_KEY in .env to store the Gmail connection")
    try:
        return TokenCipher(settings.paisa_token_key.get_secret_value())
    except (ValueError, binascii.Error) as error:
        raise MissingKey("PAISA_TOKEN_KEY in .env is not a valid key") from error


@dataclass(frozen=True)
class GoogleToken:
    info: dict  # what google.oauth2.credentials.Credentials.to_json() gives
    connected_at: datetime
    last_synced_at: datetime | None
    needs_reconnect: bool


def _seal(info: dict, cipher: TokenCipher) -> bytes:
    return cipher.encrypt(json.dumps(info).encode())


def save_token(conn: Connection, info: dict, cipher: TokenCipher, now: datetime) -> None:
    """A new grant. The last sync time is kept, so reconnecting doesn't re-read old mail."""
    blob = _seal(info, cipher)
    conn.execute(
        pg_insert(oauth_tokens)
        .values(provider=GOOGLE, token_blob=blob, connected_at=now, needs_reconnect=False)
        .on_conflict_do_update(
            index_elements=["provider"],
            set_={"token_blob": blob, "connected_at": now, "needs_reconnect": False},
        )
    )


def load_token(conn: Connection, cipher: TokenCipher) -> GoogleToken | None:
    c = oauth_tokens.c
    row = conn.execute(
        select(c.token_blob, c.connected_at, c.last_synced_at, c.needs_reconnect).where(
            c.provider == GOOGLE
        )
    ).first()
    if row is None:
        return None
    info = json.loads(cipher.decrypt(row.token_blob))
    return GoogleToken(info, row.connected_at, row.last_synced_at, row.needs_reconnect)


def _set(conn: Connection, **values) -> None:
    conn.execute(update(oauth_tokens).where(oauth_tokens.c.provider == GOOGLE).values(**values))


def mark_reconnect(conn: Connection) -> None:
    _set(conn, needs_reconnect=True)


def mark_synced(conn: Connection, at: datetime) -> None:
    _set(conn, last_synced_at=at)


def last_synced(conn: Connection) -> datetime | None:
    return conn.execute(
        select(oauth_tokens.c.last_synced_at).where(oauth_tokens.c.provider == GOOGLE)
    ).scalar()


@dataclass(frozen=True)
class TokenStatus:
    connected_at: datetime
    last_synced_at: datetime | None
    needs_reconnect: bool


def token_status(conn: Connection) -> TokenStatus | None:
    """The connection's state, without opening the encrypted grant."""
    c = oauth_tokens.c
    row = conn.execute(
        select(c.connected_at, c.last_synced_at, c.needs_reconnect).where(c.provider == GOOGLE)
    ).first()
    return None if row is None else TokenStatus(*row)
