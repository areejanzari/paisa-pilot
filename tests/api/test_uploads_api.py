import pytest

from paisa_pilot.api.uploads import MAX_UPLOAD_BYTES

ACCOUNT = "test-upload"


def post(client, pdf: bytes, account: str = ACCOUNT, password: str | None = None):
    data = {"account": account}
    if password is not None:
        data["password"] = password
    return client.post("/statements", data=data, files={"file": ("s.pdf", pdf, "application/pdf")})


# --- Refused before the database is used ---


def test_not_a_pdf_is_refused(unit_client):
    response = post(unit_client, b"\xff\xd8\xff\xe0 a jpeg")

    assert response.status_code == 422
    assert response.json()["detail"] == "not a PDF"


def test_too_big_is_refused(unit_client):
    response = post(unit_client, b"%PDF-" + b"0" * MAX_UPLOAD_BYTES)

    assert response.status_code == 413


def test_bad_account_label_is_refused(unit_client):
    assert post(unit_client, b"%PDF-", account="my account").status_code == 422


def test_limit_is_twenty_megabytes():
    assert MAX_UPLOAD_BYTES == 20 * 1024 * 1024


# --- Against Postgres ---


@pytest.mark.integration
def test_upload_saves_and_categorises(client_with_model, statement_pdf):
    response = post(client_with_model, statement_pdf().read_bytes())

    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["already_imported"], body["inserted"], body["skipped"]) == (
        "verified",
        False,
        4,
        0,
    )
    assert body["categorised"] is True
    assert body["from_model"] + body["from_earlier"] == 4
    assert body["left_empty"] == 0


@pytest.mark.integration
def test_same_file_twice_saves_nothing_new(client_with_model, statement_pdf):
    pdf = statement_pdf().read_bytes()
    post(client_with_model, pdf)

    again = post(client_with_model, pdf).json()

    assert (again["already_imported"], again["inserted"]) == (True, 0)


@pytest.mark.integration
def test_upload_without_openai_still_saves(client, statement_pdf):
    body = post(client, statement_pdf().read_bytes()).json()

    assert (body["inserted"], body["categorised"]) == (4, False)


@pytest.mark.integration
def test_locked_pdf_needs_its_password(client, statement_pdf):
    pdf = statement_pdf(password="secret").read_bytes()

    missing = post(client, pdf)
    wrong = post(client, pdf, password="wrong")
    right = post(client, pdf, password="secret")

    assert (missing.status_code, wrong.status_code) == (422, 422)
    assert missing.json()["detail"] == "password needed or wrong"
    assert right.json()["inserted"] == 4


@pytest.mark.integration
def test_label_is_normalised(client, statement_pdf, conn):
    from sqlalchemy import select

    from paisa_pilot.storage.schema import statements

    post(client, statement_pdf().read_bytes(), account="  Test-Upload ")

    accounts = conn.execute(select(statements.c.account)).scalars().all()
    assert ACCOUNT in accounts


def test_damaged_pdf_is_refused(unit_client):
    response = post(unit_client, b"%PDF-1.4 garbage")

    assert response.status_code == 422
    assert "damaged" in response.json()["detail"]


@pytest.mark.integration
def test_model_failure_keeps_the_statement(conn, statement_pdf):
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select

    from paisa_pilot.api import create_app
    from paisa_pilot.api.deps import get_classifier, get_conn
    from paisa_pilot.storage.schema import transactions

    def failing_model(items):
        raise RuntimeError("rate limited")

    app = create_app("real")
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_classifier] = lambda: failing_model
    with TestClient(app) as client:
        response = post(client, statement_pdf().read_bytes())

    assert response.status_code == 200
    body = response.json()
    assert (body["inserted"], body["categorised"]) == (4, False)
    assert body["categorise_error"] == "the model could not be reached; try again later"
    stored = conn.execute(
        select(func.count()).select_from(transactions).where(transactions.c.account == ACCOUNT)
    ).scalar()
    assert stored == 4


@pytest.mark.integration
def test_upload_never_writes_the_statement_to_disk(client, statement_pdf, monkeypatch):
    import tempfile

    def no_disk(*args, **kwargs):
        raise AssertionError("the statement must stay in memory")

    for name in ("mkstemp", "NamedTemporaryFile", "TemporaryFile", "SpooledTemporaryFile"):
        monkeypatch.setattr(tempfile, name, no_disk)
    pdf = statement_pdf().read_bytes()

    response = post(client, pdf)

    assert response.status_code == 200
    assert response.json()["inserted"] == 4


def test_uploads_up_to_the_limit_are_held_in_memory():
    from starlette.formparsers import MultiPartParser

    import paisa_pilot.api  # noqa: F401  (the app sets the limit when it loads)

    # Starlette writes a file part to disk once it grows past spool_max_size.
    assert MultiPartParser.spool_max_size > MAX_UPLOAD_BYTES


def call_app(headers: list[tuple[bytes, bytes]]) -> tuple[int, bool]:
    """POST /statements straight to the app; return the status and whether the body was read."""
    import asyncio

    from paisa_pilot.api import create_app

    read = False
    sent = []

    async def receive():
        nonlocal read
        read = True
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/statements",
        "raw_path": b"/statements",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"multipart/form-data; boundary=x"), *headers],
        "client": ("test", 1),
        "server": ("test", 80),
    }
    asyncio.run(create_app("real")(scope, receive, send))
    return sent[0]["status"], read


def test_a_huge_upload_is_refused_before_it_is_received():
    status, read = call_app([(b"content-length", str(2 * 1024**3).encode())])

    assert status == 413
    assert read is False


def test_an_upload_without_a_size_is_refused_before_it_is_received():
    status, read = call_app([])

    assert status == 411
    assert read is False
