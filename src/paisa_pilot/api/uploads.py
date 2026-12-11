"""Upload a bank statement PDF: read it, save it, then categorise what is new."""

import argparse
import logging
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.formparsers import MultiPartParser
from starlette.types import ASGIApp, Receive, Scope, Send

from paisa_pilot.api.deps import ClassifierDep, ConnDep
from paisa_pilot.categoriser import categorise
from paisa_pilot.importer import account_label, import_statement
from paisa_pilot.parsers.bank.reader import NoTextLayer, StatementLocked, UnreadablePDF
from paisa_pilot.storage.repository import StatementRejected

router = APIRouter()
log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
FORM_OVERHEAD_BYTES = 64 * 1024  # the account, password and multipart boundaries
UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT

# Starlette moves an uploaded file to a temporary file on disk past 1 MB. A statement
# must never touch the disk, so it stays in memory up to the limit; UploadSizeLimit
# refuses anything bigger before it is received.
MultiPartParser.spool_max_size = MAX_UPLOAD_BYTES + FORM_OVERHEAD_BYTES


class UploadSizeLimit:
    """Refuse a statement upload that is too big, or of unknown size, before reading it."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "POST" and scope["path"] == "/statements":
            length = dict(scope["headers"]).get(b"content-length", b"")
            if not length.isdigit():
                refusal = JSONResponse(
                    {"detail": "the upload must say its size"},
                    status.HTTP_411_LENGTH_REQUIRED,
                )
                return await refusal(scope, receive, send)
            if int(length) > MAX_UPLOAD_BYTES + FORM_OVERHEAD_BYTES:
                refusal = JSONResponse(
                    {"detail": "a statement must be under 20 MB"},
                    status.HTTP_413_CONTENT_TOO_LARGE,
                )
                return await refusal(scope, receive, send)
        await self.app(scope, receive, send)


class UploadResult(BaseModel):
    status: str
    already_imported: bool
    inserted: int
    skipped: int
    categorised: bool
    from_model: int = 0
    from_earlier: int = 0
    left_empty: int = 0
    categorise_error: str | None = None


@router.post("/statements")
def upload_statement(
    file: Annotated[UploadFile, File()],
    account: Annotated[str, Form()],
    conn: ConnDep,
    classify: ClassifierDep,
    password: Annotated[str | None, Form()] = None,
) -> UploadResult:
    try:
        label = account_label(account)
    except argparse.ArgumentTypeError as error:
        raise HTTPException(UNPROCESSABLE, str(error)) from error

    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "a statement must be under 20 MB")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(UNPROCESSABLE, "not a PDF")

    try:
        result, saved = import_statement(conn, content, label, password or None)
    except StatementLocked as error:
        raise HTTPException(UNPROCESSABLE, "password needed or wrong") from error
    except (NoTextLayer, UnreadablePDF, StatementRejected) as error:
        raise HTTPException(UNPROCESSABLE, str(error)) from error

    answer = UploadResult(
        status=result.status.value,
        already_imported=saved.already_imported,
        inserted=saved.inserted,
        skipped=saved.skipped,
        categorised=classify is not None,
    )
    if classify is not None:
        # A savepoint: if the model fails, only the labels are undone and the statement
        # stays saved. Empty labels are filled on the next upload or categoriser run.
        try:
            with conn.begin_nested():
                counts = categorise(conn, classify, label)
        except Exception as error:  # any model or network failure
            log.warning("categorising failed: %s", type(error).__name__)  # never the data
            answer.categorised = False
            answer.categorise_error = "the model could not be reached; try again later"
        else:
            answer.from_model = counts.from_model
            answer.from_earlier = counts.from_earlier
            answer.left_empty = counts.left_empty
    return answer
