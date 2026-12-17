"""MCP server orders: logika nástrojů a skutečný běh přes MCP protokol (stdio)."""

import json
import os
import subprocess
import sys

import anyio
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.exceptions import ToolError

import orders_server
import seed_data
from conftest import ROOT

SERVER = str(ROOT / "mcp_server" / "orders_server.py")


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = seed_data.write_orders_db(tmp_path / "orders.db")
    monkeypatch.setattr(orders_server, "DB_PATH", path)
    return path


def test_existing_order_has_status_items_and_tracking(db):
    order = orders_server.lookup_order("ps-1002")
    assert order["found"] is True
    assert order["status"] == "odeslána"
    assert order["tracking_no"] == "PPL7700123"
    assert order["items"] == [{"sku": "PS-BUNDA-ZIMA", "size": "S", "quantity": 1, "unit_price": 4490}]
    assert order["total_czk"] == 4490


def test_missing_order_is_reported_not_invented(db):
    order = orders_server.lookup_order("PS-99999")
    assert order == {"found": False, "order_id": "PS-99999", "message": "Objednávka v databázi neexistuje."}


def test_invalid_order_id(db):
    assert orders_server.lookup_order("DROP TABLE orders")["found"] is False


def test_orders_by_email(db):
    result = orders_server.lookup_orders_by_email("Jan.Testovaci@example.com")
    assert [o["order_id"] for o in result["orders"]] == ["PS-1001", "PS-1004"]
    assert orders_server.lookup_orders_by_email("nikdo@example.com")["found"] is False


def test_db_error_becomes_tool_error(tmp_path, monkeypatch):
    monkeypatch.setattr(orders_server, "DB_PATH", tmp_path / "zmizela.db")
    with pytest.raises(ToolError, match="není dostupná"):
        orders_server.lookup_order("PS-1001")


def test_server_refuses_to_start_without_db(tmp_path):
    env = {**os.environ, "ORDERS_DB": str(tmp_path / "neni.db")}
    proc = subprocess.run([sys.executable, SERVER], env=env, capture_output=True, text=True, timeout=30,
                          encoding="utf-8")
    assert proc.returncode == 1
    assert "neexistuje" in proc.stderr


def test_server_over_mcp_protocol(db):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=[SERVER], env={**os.environ, "ORDERS_DB": str(db)})
        async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            tools = {t.name for t in (await session.list_tools()).tools}
            assert tools == {"get_order", "find_orders_by_email"}
            result = await session.call_tool("get_order", {"order_id": "PS-1006"})
            assert not result.isError
            payload = json.loads(result.content[0].text)
            assert payload["status"] == "odeslána" and payload["carrier"] == "Česká pošta"

    anyio.run(run)
