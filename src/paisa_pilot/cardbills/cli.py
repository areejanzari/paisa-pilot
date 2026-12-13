import json
from datetime import UTC, datetime
from pathlib import Path

from paisa_pilot.cardbills.mailbox import SCOPES, gmail_mailbox
from paisa_pilot.cardbills.sync import sync_now
from paisa_pilot.config import get_mode, get_settings
from paisa_pilot.db import get_engine
from paisa_pilot.storage.tokens import MissingKey, get_cipher, save_token


def make_flow(client_file: Path):
    from google_auth_oauthlib.flow import InstalledAppFlow

    return InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES)


def connect_main() -> int:
    if get_mode() != "real":
        print("refused: Gmail is connected only in the real setup (PAISA_MODE=real)")
        return 2
    settings = get_settings()
    if settings.gmail_client_file is None:
        print("set GMAIL_CLIENT_FILE in .env to the OAuth client file from Google Cloud")
        return 1
    try:
        cipher = get_cipher(settings)
    except MissingKey as error:
        print(error)
        return 1
    credentials = make_flow(settings.gmail_client_file).run_local_server(port=0)
    granted = set(getattr(credentials, "granted_scopes", None) or credentials.scopes or [])
    if granted != set(SCOPES):
        print("refused: Google granted more than read-only Gmail access; nothing saved")
        return 1
    with get_engine().begin() as conn:
        save_token(conn, json.loads(credentials.to_json()), cipher, datetime.now(UTC))
    print("Gmail connected (read-only)")
    return 0


def sync_main() -> int:
    if get_mode() != "real":
        print("in the demo, bills are read by reset-demo and POST /bills/sync")
        return 2
    try:
        cipher = get_cipher()
    except MissingKey as error:
        print(error)
        return 1
    with get_engine().begin() as conn:
        report = sync_now(conn, lambda c: gmail_mailbox(c, cipher), datetime.now(UTC))
    if report.status == "not_connected":
        print("Gmail is not connected: run uv run gmail-connect")
        return 1
    if report.status == "needs_reconnect":
        print("Gmail needs reconnecting: run uv run gmail-connect")
        return 1
    print(
        f"new bills: {report.new_bills}, couldn't read: {report.unread}, "
        f"already seen: {report.already_seen}"
    )
    return 0
