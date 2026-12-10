"""Checks the gateway runs on every request, whichever server the tool belongs to."""

import json
import logging
import time
from collections.abc import Collection, Sequence

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import Tool, ToolResult
from mcp import types as mt

from paisa_pilot.mcp.masking import mask_value

audit_log = logging.getLogger("paisa_pilot.audit")


class AllowlistMiddleware(Middleware):
    """Only tools on the allowlist can be seen or called.

    Hiding a tool from the list is not enough: a client can still call it by name. So
    every call is checked too.
    """

    def __init__(self, allowed: Collection[str]) -> None:
        self.allowed = frozenset(allowed)

    async def on_list_tools(
        self, context: MiddlewareContext[mt.ListToolsRequest], call_next: CallNext
    ) -> Sequence[Tool]:
        tools = await call_next(context)
        return [tool for tool in tools if tool.name in self.allowed]

    async def on_call_tool(
        self, context: MiddlewareContext[mt.CallToolRequestParams], call_next: CallNext
    ) -> ToolResult:
        if context.message.name not in self.allowed:
            raise ToolError(f"tool '{context.message.name}' is not allowed")
        return await call_next(context)


class AuditMiddleware(Middleware):
    """One log line per tool call: which tool, which argument names, outcome and time taken.

    Argument values are not logged: they can hold personal details, and the names are
    enough to see what an agent asked for.
    """

    async def on_call_tool(
        self, context: MiddlewareContext[mt.CallToolRequestParams], call_next: CallNext
    ) -> ToolResult:
        started = time.perf_counter()
        outcome = "error"
        try:
            result = await call_next(context)
            outcome = "ok"
            return result
        finally:
            audit_log.info(
                json.dumps(
                    {
                        "tool": context.message.name,
                        "arguments": sorted((context.message.arguments or {}).keys()),
                        "outcome": outcome,
                        "ms": round((time.perf_counter() - started) * 1000, 1),
                    }
                )
            )


class MaskingMiddleware(Middleware):
    """Mask personal identifiers in every tool result before it leaves the gateway."""

    async def on_call_tool(
        self, context: MiddlewareContext[mt.CallToolRequestParams], call_next: CallNext
    ) -> ToolResult:
        result = await call_next(context)
        content = [
            block.model_copy(update={"text": mask_value(block.text)})
            if isinstance(block, mt.TextContent)
            else block
            for block in result.content
        ]
        return ToolResult(
            content=content,
            structured_content=mask_value(result.structured_content),
            meta=result.meta,
            is_error=result.is_error,
        )
