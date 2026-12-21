import json
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Literal

from fastmcp import FastMCP
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from paisa_pilot.agent import TooManySteps, run_agent, tokens_used
from paisa_pilot.calculator import CalcError, calculate
from paisa_pilot.guardrails.check import REFUSALS, UNAVAILABLE, Guard
from paisa_pilot.guardrails.intent import IntentChecker
from paisa_pilot.guardrails.screen import Screened, screen
from paisa_pilot.mcp.masking import mask_text
from paisa_pilot.memory import (
    NO_MEMORY,
    MemoryContext,
    Suggestion,
    earlier_messages,
    earlier_sources,
    fact_sources,
    memory_note,
    remember_tool,
)
from paisa_pilot.numbercheck import UNVERIFIED, answer_problem, calculator_numbers, quoted_dates
from paisa_pilot.tracing import NO_TRACE, QuestionTrace

FAILED = "I couldn't answer that. Try asking it more simply."
PREVIEW_CHARS = 200

RETRY_NOTE = (
    "Your answer above was not sent to the user, because it failed the check: {problem}. "
    "Write the whole answer to the user's question again, with every number copied from a "
    "tool result. Do not mention this note, the check or the earlier answer."
)


def retry_note(problem: str) -> str:
    return RETRY_NOTE.format(problem=problem.strip().rstrip("."))


@dataclass(frozen=True)
class TraceItem:
    tool: str
    arguments: dict[str, Any]
    preview: str


@dataclass(frozen=True)
class ChatReply:
    answer: str
    status: str
    attempts: int
    trace: tuple[TraceItem, ...]
    input_tokens: int
    output_tokens: int
    suggestion: Suggestion | None = None
    quoted_dates: tuple[date, ...] = field(default=())


class CalculatorArgs(BaseModel):
    op: Literal["add", "subtract", "multiply", "divide", "percent_of", "percent_change"]
    numbers: list[str | int | float]


def calculator_tool(seen: list[str]) -> BaseTool:
    """The calculator, checking its inputs against the numbers seen so far in this question."""

    async def run(op: str, numbers: list[str | int | float]) -> str:
        try:
            done = calculate(op, [str(n) for n in numbers], calculator_numbers(seen))
        except CalcError as error:
            return f"error: {error}"  # not added to seen: a refused number stays refused
        text = json.dumps({"result": done.result, "calculation": done.text}, ensure_ascii=False)
        seen.append(text)
        return text

    return StructuredTool.from_function(
        coroutine=run,
        name="calculator",
        description=(
            "Exact arithmetic on numbers copied from tool results: add, subtract, multiply, "
            "divide, percent_of (a as % of b) and percent_change (from a to b). Use it for any "
            "difference, total, average or percentage no tool gives."
        ),
        args_schema=CalculatorArgs,
    )


def _trace(messages: list[BaseMessage]) -> tuple[TraceItem, ...]:
    results = {m.tool_call_id: m for m in messages if isinstance(m, ToolMessage)}
    items = []
    for message in messages:
        if not isinstance(message, AIMessage):
            continue
        for call in message.tool_calls:
            result = results.get(call["id"])
            preview = "" if result is None else str(result.content)[:PREVIEW_CHARS]
            items.append(TraceItem(call["name"], dict(call["args"]), preview))
    return tuple(items)


def _reply(messages: list[BaseMessage], answer: str, status: str, attempts: int) -> ChatReply:
    used_in, used_out = tokens_used(messages)
    return ChatReply(answer, status, attempts, _trace(messages), used_in, used_out)


def _answer_checked(reply: ChatReply, done: Screened) -> ChatReply:
    """The reply after the answer check: refused, unavailable, masked or unchanged."""
    reply = replace(
        reply,
        input_tokens=reply.input_tokens + done.input_tokens,
        output_tokens=reply.output_tokens + done.output_tokens,
    )
    if done.outcome == "blocked" and done.reason is not None:
        return replace(reply, answer=REFUSALS[done.reason], status="refused")
    if done.outcome == "unavailable":
        return replace(reply, answer=UNAVAILABLE, status="unavailable")
    if done.outcome == "masked" and done.text is not None:
        return replace(reply, answer=done.text)
    return reply


async def chat(
    question: str,
    model: BaseChatModel,
    gateway: FastMCP,
    today: date,
    token_limit: int | None = None,
    guard: Guard | None = None,
    trace: QuestionTrace = NO_TRACE,
    intent: IntentChecker | None = None,
    memory: MemoryContext = NO_MEMORY,
) -> ChatReply:
    """Answer one question. `token_limit` covers both tries together; past it, the
    question stops with FAILED (its tokens still counted). With a guard, a blocked question
    never reaches the model. A topic block can be lifted by `intent`, a second opinion
    on what the text really asks or claims; its tokens are added to the reply's.
    `memory` gives the earlier turns and remembered facts; a checked reply may carry one
    suggested fact, which is saved only if the user agrees."""
    question = mask_text(question)  # the model, the guard and the trace see it masked
    trace.event(
        "memory",
        {"facts": len(memory.facts), "turns": len(memory.turns), "faded": memory.faded},
    )
    asked = Screened("allowed")
    if guard is not None:
        asked = await screen(question, "question", guard, intent, trace)
        used = (asked.input_tokens, asked.output_tokens)
        if asked.outcome == "blocked" and asked.reason is not None:
            return ChatReply(REFUSALS[asked.reason], "refused", 0, (), *used)
        if asked.outcome == "unavailable":
            return ChatReply(UNAVAILABLE, "unavailable", 0, (), *used)
    reply = await _answer(question, model, gateway, today, token_limit, trace, memory)
    reply = replace(
        reply,
        input_tokens=reply.input_tokens + asked.input_tokens,
        output_tokens=reply.output_tokens + asked.output_tokens,
    )
    if guard is not None and reply.status == "checked":  # fixed texts need no check
        reply = _answer_checked(reply, await screen(reply.answer, "answer", guard, intent, trace))
    if reply.status != "checked":
        return replace(reply, suggestion=None, quoted_dates=())
    if reply.suggestion is not None:
        trace.event("memory_suggestion", {"subject": reply.suggestion.subject})
    return reply


async def _answer(
    question: str,
    model: BaseChatModel,
    gateway: FastMCP,
    today: date,
    token_limit: int | None,
    trace: QuestionTrace,
    memory: MemoryContext,
) -> ChatReply:
    seen = [
        question,
        today.isoformat(),
        *earlier_sources(memory.turns),
        *fact_sources(memory.facts),
    ]
    suggestions: list[Suggestion] = []
    tools = [calculator_tool(seen), remember_tool(suggestions)]
    note = memory_note(memory.facts)
    messages: list[BaseMessage] = [*earlier_messages(memory.turns), HumanMessage(question)]
    for attempt in (1, 2):
        try:
            messages = await run_agent(
                messages,
                model,
                gateway,
                today,
                tools,
                seen,
                token_limit,
                trace.callbacks,
                memory_note=note,
            )
        except TooManySteps as stopped:  # too many steps or tokens
            return _reply(stopped.messages, FAILED, "failed", attempt)
        answer = messages[-1].text.strip()
        problem = answer_problem(answer, seen)
        if problem is None:
            checked = _reply(messages, answer, "checked", attempt)
            return replace(
                checked,
                suggestion=suggestions[0] if suggestions else None,
                quoted_dates=quoted_dates(answer, seen),
            )
        trace.event("number_check", {"attempt": attempt, "problem": problem})
        if attempt == 2:
            break
        messages = [*messages, SystemMessage(retry_note(problem))]
    return _reply(messages, UNVERIFIED, "unverified", 2)
