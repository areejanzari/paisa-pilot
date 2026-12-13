"""The chat: one question in, a checked answer and the tools it used out.

A daily token limit (tokens sent and received together) is checked before the model is
called; past it, nothing is sent to the model that day. One question is also stopped once
it passes its own token limit.
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from paisa_pilot.api.deps import ChatModelDep, GatewayDep, UsageTxDep
from paisa_pilot.chat import chat
from paisa_pilot.config import get_settings
from paisa_pilot.jsonable import as_json
from paisa_pilot.storage.chat_usage import reserve_question, settle_question

router = APIRouter()

LIMIT_REAL = "Daily chat limit reached. Try again tomorrow."
LIMIT_DEMO = "Demo limit reached for today."
NOT_SET_UP = "chat is not set up: set OPENAI_API_KEY and OPENAI_MODEL in .env"
# Held for each question while it runs, then swapped for the tokens it really used (more or
# less than this). It keeps questions sent together from all slipping under the limit.
HOLD_TOKENS = 10_000


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)


@router.post("/chat")
async def post_chat(
    body: ChatIn,
    request: Request,
    model: ChatModelDep,
    gateway: GatewayDep,
    usage_tx: UsageTxDep,
) -> dict[str, Any]:
    question = body.question.strip()
    if not question:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ask a question")
    if model is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_SET_UP)

    settings = get_settings()
    today = date.today()
    with usage_tx() as conn:
        reserved = reserve_question(conn, today, HOLD_TOKENS, settings.chat_daily_tokens)
    if not reserved:
        limit = LIMIT_DEMO if request.app.state.mode == "demo" else LIMIT_REAL
        return {"answer": limit, "status": "limit_reached", "attempts": 0, "trace": []}

    try:
        reply = await chat(question, model, gateway, today, settings.chat_question_max_tokens)
    except Exception as error:  # the model service down, a timeout, a bad key
        # The hold stays counted: tokens may have been used before the failure.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "the chat model could not be reached"
        ) from error

    with usage_tx() as conn:
        settle_question(conn, today, reply.input_tokens, reply.output_tokens, HOLD_TOKENS)
    return {
        "answer": reply.answer,
        "status": reply.status,
        "attempts": reply.attempts,
        "trace": as_json(list(reply.trace)),
    }
