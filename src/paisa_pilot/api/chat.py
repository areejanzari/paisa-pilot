"""The chat: one question in, a checked answer out.

A daily token limit (tokens sent and received together) is checked before the model is
called; past it, nothing is sent to the model that day. One question is also stopped once
it passes its own token limit. The Bedrock guardrail checks the question and the answer;
a refused question still costs REFUSED_TOKENS, so refusals can't be sent without limit.
Every question is traced for the owner when Langfuse is set up.

Memory: the last turns of the conversation (sent back by its id) and the remembered facts
are loaded before the question, and the turn is saved after it. A fact the answer
remembered is saved straight away (in the user's own words only) and told in `memory`.
A daily-limit stop or a model error leaves the conversation as it was.
"""

import logging
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from paisa_pilot.api.deps import ChatModelDep, GatewayDep, GuardDep, TracerDep, UsageTxDep
from paisa_pilot.api.memory import count_usage, notice_json
from paisa_pilot.chat import ChatReply, chat
from paisa_pilot.config import get_settings
from paisa_pilot.guardrails.intent import ModelIntentChecker
from paisa_pilot.memory import auto_save, keep_memory, open_memory
from paisa_pilot.storage.chat_usage import reserve_question, settle_question
from paisa_pilot.storage.install import install_id
from paisa_pilot.tracing import NO_TRACER

router = APIRouter()

LIMIT_REAL = "Daily chat limit reached. Try again tomorrow."
LIMIT_DEMO = "Demo limit reached for today."
NOT_SET_UP = "chat is not set up: set OPENAI_API_KEY and OPENAI_MODEL in .env"
# Held for each question while it runs, then swapped for the tokens it really used (more or
# less than this). It keeps questions sent together from all slipping under the limit.
HOLD_TOKENS = 10_000
# The least a refused question costs, so refusals can't be sent without limit.
REFUSED_TOKENS = 1_000
# Shown under the chat box by the dashboard.
PRIVACY_NOTE = (
    "Chats are logged to improve answers. Phone numbers, UPI ids and account numbers are hidden."
)


class ChatIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)
    conversation_id: str | None = Field(None, max_length=36)  # from an earlier answer


def charged_tokens(reply: ChatReply) -> tuple[int, int]:
    """Tokens to count for a reply: what it used, and at least REFUSED_TOKENS if refused."""
    used_in, used_out = reply.input_tokens, reply.output_tokens
    if reply.status in ("refused", "unavailable"):
        used_in = max(used_in, REFUSED_TOKENS - used_out)
    return used_in, used_out


@router.post("/chat")
async def post_chat(
    body: ChatIn,
    request: Request,
    model: ChatModelDep,
    gateway: GatewayDep,
    usage_tx: UsageTxDep,
    guard: GuardDep,
    tracer: TracerDep,
) -> dict[str, Any]:
    question = body.question.strip()
    if not question:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ask a question")
    if model is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, NOT_SET_UP)

    settings = get_settings()
    today = date.today()
    now = datetime.now(UTC)
    mode = request.app.state.mode
    with usage_tx() as conn:
        me = install_id(conn)  # whose memory; accounts can come later
        conversation_id, memory = open_memory(conn, me, body.conversation_id, now)
    user_id = "demo" if mode == "demo" or tracer is NO_TRACER else me
    trace = tracer.start(question, user_id, [mode, "guardrail:on" if guard else "guardrail:off"])

    with usage_tx() as conn:
        reserved = reserve_question(conn, today, HOLD_TOKENS, settings.chat_daily_tokens)
    if not reserved:
        limit = LIMIT_DEMO if mode == "demo" else LIMIT_REAL
        trace.finish(limit, "limit_reached", 0, 0, 0)
        return {
            "answer": limit,
            "status": "limit_reached",
            "attempts": 0,
            "conversation_id": body.conversation_id,
            "memory": None,
        }

    try:
        reply = await chat(
            question,
            model,
            gateway,
            today,
            settings.chat_question_max_tokens,
            guard=guard,
            trace=trace,
            intent=ModelIntentChecker(model) if guard is not None else None,
            memory=memory,
        )
    except Exception as error:  # the model service down, a timeout, a bad key
        trace.finish("", "error", 0, 0, 0, error=type(error).__name__)
        # The hold stays counted: tokens may have been used before the failure.
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "the chat model could not be reached"
        ) from error

    used_in, used_out = charged_tokens(reply)
    with usage_tx() as conn:
        settle_question(conn, today, used_in, used_out, HOLD_TOKENS)
        conversation_id = keep_memory(
            conn,
            me,
            conversation_id,
            question,
            reply.answer,
            reply.status,
            reply.quoted_dates,
            now,
        )
    trace.finish(reply.answer, reply.status, reply.attempts, used_in, used_out)
    notice = None
    if reply.suggestion is not None:  # only on a checked answer
        try:  # the answer is already paid for and stored: a saving error must not lose it
            with usage_tx() as conn:
                notice = await auto_save(
                    conn,
                    me,
                    reply.suggestion,
                    question,
                    memory.facts,
                    now,
                    guard=guard,
                    intent=ModelIntentChecker(model) if guard is not None else None,
                    tracer=tracer,
                    trace_user=user_id,
                    tags=[mode, "memory"],
                    record_usage=lambda i, o: count_usage(usage_tx, i, o),
                )
        except Exception:
            logging.getLogger(__name__).exception("saving a fact failed")
            notice = None
    return {
        "answer": reply.answer,
        "status": reply.status,
        "attempts": reply.attempts,
        "conversation_id": conversation_id,
        "memory": notice_json(notice),
    }
