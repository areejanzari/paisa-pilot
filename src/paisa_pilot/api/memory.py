"""Remembered facts: list, save (only on the user's yes), delete one or all.

A fact is checked like a question before it is saved (Bedrock, then the intent second
opinion on a topic block). Past the budget the lowest-scoring fact is forgotten; the
response never says so, only the owner's trace does.
"""

from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from paisa_pilot.api.deps import ChatModelDep, ConnDep, GuardDep, TracerDep, UsageTxDep
from paisa_pilot.guardrails.intent import ModelIntentChecker
from paisa_pilot.memory import NotSaved, confirm_fact
from paisa_pilot.storage.chat_usage import add_usage
from paisa_pilot.storage.facts import Fact, FactError, clear_facts, delete_fact, load_facts
from paisa_pilot.storage.install import install_id

router = APIRouter(prefix="/memory")


class FactIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=500)  # the exact limits are checked by clean_fact
    subject: str = Field(max_length=100)
    replaces: int | None = None


def _shown(fact: Fact) -> dict[str, Any]:
    return {
        "id": fact.id,
        "subject": fact.subject,
        "text": fact.text,
        "last_used": fact.last_used_at.date().isoformat(),
    }


def _count(usage_tx, used_in: int, used_out: int) -> None:
    """Count second-opinion tokens in their own transaction (a refusal rolls the request's
    back), on the same local day as /chat."""
    with usage_tx() as conn:
        add_usage(conn, date.today(), used_in, used_out)


@router.get("/facts")
def list_facts(conn: ConnDep) -> list[dict[str, Any]]:
    facts, _ = load_facts(conn, install_id(conn), datetime.now(UTC))
    return [_shown(f) for f in facts]


@router.post("/facts", status_code=status.HTTP_201_CREATED)
async def add_fact(
    body: FactIn,
    request: Request,
    conn: ConnDep,
    guard: GuardDep,
    model: ChatModelDep,
    tracer: TracerDep,
    usage_tx: UsageTxDep,
) -> dict[str, Any]:
    me = install_id(conn)
    mode = request.app.state.mode
    try:
        saved = await confirm_fact(
            conn,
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
            record_usage=lambda used_in, used_out: _count(usage_tx, used_in, used_out),
        )
    except FactError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from None
    except NotSaved as refused:
        code = 503 if refused.unavailable else status.HTTP_422_UNPROCESSABLE_CONTENT
        raise HTTPException(code, str(refused)) from None
    return _shown(saved.fact)


@router.delete("/facts/{fact_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_fact(fact_id: int, conn: ConnDep) -> Response:
    if not delete_fact(conn, install_id(conn), fact_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such fact")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/facts", status_code=status.HTTP_204_NO_CONTENT)
def remove_all_facts(conn: ConnDep) -> Response:
    clear_facts(conn, install_id(conn))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
