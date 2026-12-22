"""Remembered facts: list, add by hand, undo, delete one or all.

A fact is checked like a question before it is saved (Bedrock, then the intent second
opinion on a topic block). Past the budget the lowest-scoring fact is forgotten; the
response never says so, only the owner's trace does.
"""

from datetime import UTC, date, datetime
from typing import Any

import anyio
from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from paisa_pilot.api.deps import ChatModelDep, ConnDep, GuardDep, TracerDep, UsageTxDep
from paisa_pilot.guardrails.intent import ModelIntentChecker
from paisa_pilot.memory import MemoryNotice, NotSaved, confirm_fact
from paisa_pilot.storage.chat_usage import add_usage
from paisa_pilot.storage.facts import (
    Fact,
    FactError,
    clear_facts,
    delete_fact,
    load_facts,
    restore_fact,
)
from paisa_pilot.storage.install import install_id

router = APIRouter(prefix="/memory")


class FactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=500)  # the exact limits are checked by clean_fact
    subject: str = Field(max_length=100)
    replaces: int | None = None


class PreviousIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(max_length=100)
    text: str = Field(max_length=500)
    told_on: date


class UndoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous: PreviousIn | None = None  # the fact an update replaced, to put back


def shown(fact: Fact) -> dict[str, Any]:
    return {
        "id": fact.id,
        "subject": fact.subject,
        "text": fact.text,
        "told_on": fact.told_on.isoformat(),
        "last_used": fact.last_used_at.date().isoformat(),
    }


def notice_json(notice: MemoryNotice | None) -> dict[str, Any] | None:
    """The memory notice for a /chat response."""
    if notice is None:
        return None
    previous = notice.previous
    return {
        "kind": notice.kind,
        "fact": None if notice.fact is None else shown(notice.fact),
        "previous": None
        if previous is None
        else {
            "subject": previous.subject,
            "text": previous.text,
            "told_on": previous.told_on.isoformat(),
        },
        "reason": notice.reason,
    }


def count_usage(usage_tx, used_in: int, used_out: int) -> None:
    """Count second-opinion tokens in their own transaction (a refusal rolls the request's
    back), on the same local day as /chat."""
    with usage_tx() as conn:
        add_usage(conn, date.today(), used_in, used_out)


def _install_id(usage_tx) -> str:
    with usage_tx() as conn:
        return install_id(conn)


@router.get("/facts")
def list_facts(conn: ConnDep) -> list[dict[str, Any]]:
    facts, _ = load_facts(conn, install_id(conn), datetime.now(UTC))
    return [shown(f) for f in facts]


@router.post("/facts", status_code=status.HTTP_201_CREATED)
async def add_fact(
    body: FactIn,
    request: Request,
    guard: GuardDep,
    model: ChatModelDep,
    tracer: TracerDep,
    usage_tx: UsageTxDep,
) -> dict[str, Any]:
    me = await anyio.to_thread.run_sync(_install_id, usage_tx)
    mode = request.app.state.mode
    try:
        saved = await confirm_fact(
            usage_tx,
            me,
            body.text,
            body.subject,
            body.replaces,
            datetime.now(UTC),
            guard=guard,
            intent=ModelIntentChecker(model) if model is not None else None,
            tracer=tracer,
            trace_user="demo" if mode == "demo" else me,
            tags=[mode, "memory"],
            record_usage=lambda used_in, used_out: count_usage(usage_tx, used_in, used_out),
        )
    except FactError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except NotSaved as refused:
        code = 503 if refused.unavailable else status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(code, str(refused)) from None
    return shown(saved.fact)


@router.post("/facts/{fact_id}/undo", status_code=status.HTTP_204_NO_CONTENT)
def undo_fact(fact_id: int, conn: ConnDep, body: UndoIn | None = None) -> Response:
    """Undo a fact the chat just remembered: delete it and, for an update, put the fact it
    replaced back with its first told-on day. 404 when it is already gone."""
    me = install_id(conn)
    if not delete_fact(conn, me, fact_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such fact")
    if body is not None and body.previous is not None:
        old = body.previous
        try:
            restore_fact(conn, me, old.text, old.subject, old.told_on, datetime.now(UTC))
        except FactError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_fact(fact_id: int, conn: ConnDep) -> Response:
    if not delete_fact(conn, install_id(conn), fact_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such fact")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/facts", status_code=status.HTTP_204_NO_CONTENT)
def remove_all_facts(conn: ConnDep) -> Response:
    clear_facts(conn, install_id(conn))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
