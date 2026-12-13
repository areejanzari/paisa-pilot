from contextlib import nullcontext
from datetime import date

import pytest
from fastmcp import Client

from paisa_pilot.demo.priya import generate
from paisa_pilot.demo.seed import seed_demo, wipe
from paisa_pilot.mcp.cardbills_server import build_cardbills_server

pytestmark = pytest.mark.anyio

END = date(2026, 12, 11)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def server_on(conn):
    return build_cardbills_server(connect=lambda: nullcontext(conn), today=lambda: END)


async def test_tools_are_read_only():
    async with Client(build_cardbills_server()) as client:
        tools = await client.list_tools()
    assert {t.name for t in tools} == {"list_bills", "list_unread"}
    assert all(t.annotations.read_only_hint for t in tools)


@pytest.mark.integration
async def test_list_bills_and_unread_on_priya(conn):
    wipe(conn)
    seed_demo(conn, generate(END))
    async with Client(server_on(conn)) as client:
        bills = (await client.call_tool("list_bills", {})).structured_content["result"]
        unread = (await client.call_tool("list_unread", {})).structured_content["result"]

    upcoming = next(b for b in bills if b["due_date"] == "2026-12-17")
    assert upcoming["card"] == "icici-amazon-pay"
    assert (upcoming["last4"], upcoming["status"], upcoming["days_left"]) == ("3307", "due", 6)
    assert "." in upcoming["total_rupees"]
    assert [u["reason"] for u in unread] == ["no_bill_figures"]
    assert not any(key.endswith("_paise") for b in bills for key in b)
