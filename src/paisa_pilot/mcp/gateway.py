"""The one MCP endpoint agents connect to.

uv run fastmcp run src/paisa_pilot/mcp/gateway.py:gateway
"""

from collections.abc import Collection, Mapping

from fastmcp import FastMCP

from paisa_pilot.mcp import finance_server
from paisa_pilot.mcp.middleware import AllowlistMiddleware, AuditMiddleware, MaskingMiddleware

# Mounted tools are named '<server>_<tool>'. A tool is only reachable if it is listed here.
ALLOWED_TOOLS = {
    "finance_list_accounts",
    "finance_get_transactions",
}


def build_gateway(servers: Mapping[str, FastMCP], allowed: Collection[str]) -> FastMCP:
    """Mount each server under its name, behind the allowlist, the audit log and masking."""
    gateway = FastMCP(
        "paisa-pilot",
        instructions="Paisa Pilot's tools for the user's own finances. Amounts are in rupees.",
    )
    for name, server in servers.items():
        gateway.mount(server, namespace=name)

    gateway.add_middleware(AuditMiddleware())
    gateway.add_middleware(AllowlistMiddleware(allowed))
    gateway.add_middleware(MaskingMiddleware())
    return gateway


gateway = build_gateway({"finance": finance_server.server}, ALLOWED_TOOLS)
