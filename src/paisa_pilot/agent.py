import argparse
import asyncio
import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from fastmcp import Client, FastMCP
from fastmcp.exceptions import ToolError
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, StructuredTool
from langchain_openai import ChatOpenAI

from paisa_pilot.config import get_settings
from paisa_pilot.mcp.gateway import gateway

INSTRUCTIONS = """You answer questions about the user's own bank transactions, using only
the tools. Today is {today}.

Rules:
- Every number in your answer must come from a tool result. Never estimate, and never add
  up amounts yourself: for totals use finance_totals_by_category, which adds up exactly.
- Copy amounts exactly as the tools give them, with the rupee sign in front.
- Call finance_list_accounts when you need account labels or the dates that have data. If
  the question asks about dates with no data, say so instead of answering with zero.
- 'person_transfer', 'unknown' and 'uncategorised' are payments not placed in a spending
  category. Mention them when they make an answer incomplete.
- You cannot move money and you do not give investment advice.
- Answer in a few short sentences of plain text, without markdown."""


@dataclass
class Answer:
    text: str
    tool_calls: list[tuple[str, dict[str, Any]]] = field(default_factory=list)


def gateway_tools(client: Client, mcp_tools: list[Any]) -> list[BaseTool]:
    """Wrap each tool the gateway lists as a LangChain tool that calls it through the client.

    Only tools the gateway lists exist for the agent, so the allowlist decides what it can do.
    """

    def make(name: str, description: str, schema: dict[str, Any]) -> BaseTool:
        async def call(**arguments: Any) -> str:
            try:
                result = await client.call_tool(name, arguments)
            except ToolError as error:
                return f"error: {error}"  # shown to the model so it can correct the call
            return json.dumps(result.structured_content, ensure_ascii=False)

        return StructuredTool.from_function(
            coroutine=call, name=name, description=description, args_schema=schema
        )

    return [make(t.name, t.description or "", t.input_schema) for t in mcp_tools]


async def ask(
    question: str, model: BaseChatModel, gateway: FastMCP, today: date | None = None
) -> Answer:
    """Run one question through the agent, with the gateway connected in memory."""
    async with Client(gateway) as client:
        tools = gateway_tools(client, await client.list_tools())
        agent = create_agent(
            model,
            tools,
            system_prompt=INSTRUCTIONS.format(today=(today or date.today()).isoformat()),
        )
        state = await agent.ainvoke({"messages": [HumanMessage(question)]})

    messages = state["messages"]
    calls = [
        (call["name"], call["args"])
        for message in messages
        if isinstance(message, AIMessage)
        for call in message.tool_calls
    ]
    # .text joins the text parts: some models reply with a list of content blocks
    # (text plus metadata) instead of a plain string.
    return Answer(text=messages[-1].text, tool_calls=calls)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ask a question about your transactions.")
    parser.add_argument("question")
    parser.add_argument("--trace", action="store_true", help="also show which tools were used")
    args = parser.parse_args(argv)

    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_model:
        print("cannot start: set OPENAI_API_KEY and OPENAI_MODEL in .env")
        return 2
    model = ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key)

    answer = asyncio.run(ask(args.question, model, gateway))
    if args.trace:
        for name, arguments in answer.tool_calls:
            print(f"[tool] {name} {json.dumps(arguments)}")
    print(answer.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
