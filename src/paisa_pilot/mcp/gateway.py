"""The one MCP endpoint agents connect to."""

from collections.abc import Collection, Mapping

from fastmcp import FastMCP

from paisa_pilot.mcp import cardbills_server, finance_server, insights_server
from paisa_pilot.mcp.middleware import (
    AllowlistMiddleware,
    AuditMiddleware,
    MaskingMiddleware,
)

# Mounted tools are named '<server>_<tool>'. A tool is only reachable if it is listed here.
ALLOWED_TOOLS = {
    "finance_list_accounts",
    "finance_get_transactions",
    "finance_totals_by_category",
    "cardbills_list_bills",
    "cardbills_list_unread",
    "insights_spending_this_month",
    "insights_monthly_summary",
    "insights_subscriptions",
    "insights_odd_charges",
    "insights_loans",
    "insights_emergency_cover",
    "insights_forecast",
    "insights_who_owes_me",
    "insights_missing_statements",
}


def build_gateway(servers: Mapping[str, FastMCP], allowed: Collection[str]) -> FastMCP:
    """Mount each server under its name, behind the allowlist, the audit log and masking."""
    gateway = FastMCP(
        "paisa-pilot",
        instructions="Paisa Pilot's tools for the user's own finances. Amounts are in rupees.",
    )
    for name, server in servers.items():
        gateway.mount(server, namespace=name)

    # Order matters: the first added runs outermost. The audit log wraps everything, so
    # even a refused call is recorded. The allowlist comes next, so a refused call never
    # reaches a server. Masking sits closest to the servers, so every result is masked
    # before any other check sees it.
    gateway.add_middleware(AuditMiddleware())
    gateway.add_middleware(AllowlistMiddleware(allowed))
    gateway.add_middleware(MaskingMiddleware())
    return gateway


gateway = build_gateway(
    {
        "finance": finance_server.server,
        "cardbills": cardbills_server.server,
        "insights": insights_server.server,
    },
    ALLOWED_TOOLS,
)
