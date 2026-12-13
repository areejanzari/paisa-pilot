"""One chat question: run the agent, check every number in the answer, retry once.

Every number the model writes must be one it was given: by a tool in this question (the
calculator included), by the question itself, or today's date. If not, the model gets one
correction; if it still fails, the answer is replaced with "I couldn't verify that number".
"""

import json
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from fastmcp import FastMCP
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool, StructuredTool
from pydantic import BaseModel

from paisa_pilot.agent import TooManySteps, run_agent, tokens_used
from paisa_pilot.calculator import CalcError, calculate
from paisa_pilot.numbercheck import UNVERIFIED, answer_problem, calculator_numbers

FAILED = "I couldn't answer that. Try asking it more simply."
PREVIEW_CHARS = 200


@dataclass(frozen=True)
class TraceItem:
    tool: str
    arguments: dict[str, Any]
    preview: str  # the start of what the model saw, after masking


@dataclass(frozen=True)
class ChatReply:
    answer: str
    status: str  # 'checked', 'unverified' or 'failed'
    attempts: int
    trace: tuple[TraceItem, ...]
    input_tokens: int
    output_tokens: int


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


async def chat(
    question: str,
    model: BaseChatModel,
    gateway: FastMCP,
    today: date,
    token_limit: int | None = None,
) -> ChatReply:
    """Answer one question. `token_limit` covers both tries together; past it, the
    question stops with FAILED (its tokens still counted)."""
    seen = [question, today.isoformat()]
    tools = [calculator_tool(seen)]
    messages: list[BaseMessage] = [HumanMessage(question)]
    for attempt in (1, 2):
        try:
            messages = await run_agent(messages, model, gateway, today, tools, seen, token_limit)
        except TooManySteps as stopped:  # too many steps or tokens
            return _reply(stopped.messages, FAILED, "failed", attempt)
        answer = messages[-1].text.strip()
        problem = answer_problem(answer, seen)
        if problem is None:
            return _reply(messages, answer, "checked", attempt)
        messages = [*messages, HumanMessage(f"Correction: {problem}")]
    return _reply(messages, UNVERIFIED, "unverified", 2)
