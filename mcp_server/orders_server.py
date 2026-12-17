"""MCP server "orders": databáze objednávek e-shopu Panenka Sport (FastMCP + SQLite).

Spouští ho Claude Code podle .mcp.json (transport stdio). Používá ho agent order-agent.

Nástroje:
    get_order(order_id)          … jedna objednávka: stav, položky, doprava
    find_orders_by_email(email)  … přehled objednávek jednoho zákazníka

Databáze se otevírá jen pro čtení. Cesta je v proměnné ORDERS_DB
(výchozí data/orders.db; relativní cesta se počítá od kořene repa).
Když databáze neexistuje, server se vůbec nespustí. Claude Code ho pak hlásí
jako "failed" a backend ukáže v UI chybu (testovací scénář 6).
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

ROOT = Path(__file__).resolve().parents[1]
ORDER_ID_RE = re.compile(r"^PS-\d{4,6}$")
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}$")


def resolve_db_path() -> Path:
    raw = os.environ.get("ORDERS_DB") or "data/orders.db"
    path = Path(raw)
    return path if path.is_absolute() else ROOT / path


DB_PATH = resolve_db_path()
mcp = FastMCP("orders")


def _connect() -> sqlite3.Connection:
    # mode=ro: server nikdy nic nezmění, a když soubor mezitím zmizí, nevytvoří prázdný.
    conn = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _items(conn: sqlite3.Connection, order_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT sku, size, quantity, unit_price FROM order_items WHERE order_id = ? ORDER BY rowid",
        (order_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def lookup_order(order_id: str) -> dict:
    """Logika nástroje get_order (samostatně kvůli testům)."""
    order_id = order_id.strip().upper()
    if not ORDER_ID_RE.match(order_id):
        return {
            "found": False,
            "order_id": order_id,
            "message": "Neplatné číslo objednávky. Očekávaný formát je PS-1234.",
        }
    try:
        with closing(_connect()) as conn:
            row = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
            if row is None:
                return {"found": False, "order_id": order_id, "message": "Objednávka v databázi neexistuje."}
            order = dict(row)
            order["items"] = _items(conn, order_id)
    except sqlite3.Error as exc:
        raise ToolError(f"Databáze objednávek není dostupná: {exc}") from exc
    order["total_czk"] = sum(i["quantity"] * i["unit_price"] for i in order["items"])
    order["found"] = True
    return order


def lookup_orders_by_email(email: str) -> dict:
    """Logika nástroje find_orders_by_email (samostatně kvůli testům)."""
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        return {"found": False, "email": email, "orders": [], "message": "Neplatná e-mailová adresa."}
    try:
        with closing(_connect()) as conn:
            rows = conn.execute(
                "SELECT order_id, created_at, status FROM orders WHERE lower(email) = ? ORDER BY created_at",
                (email,),
            ).fetchall()
    except sqlite3.Error as exc:
        raise ToolError(f"Databáze objednávek není dostupná: {exc}") from exc
    orders = [dict(r) for r in rows]
    result = {"found": bool(orders), "email": email, "orders": orders}
    if not orders:
        result["message"] = "K tomuto e-mailu nemáme žádnou objednávku."
    return result


@mcp.tool()
def get_order(order_id: str) -> dict:
    """Najde objednávku podle čísla a vrátí její stav, položky, dopravce a číslo zásilky.

    Když objednávka neexistuje, vrátí found=false. Nic si nedomýšlej.

    Args:
        order_id: Číslo objednávky ve tvaru PS-1234.
    """
    return lookup_order(order_id)


@mcp.tool()
def find_orders_by_email(email: str) -> dict:
    """Vrátí seznam objednávek zákazníka podle e-mailu (číslo, datum, stav).

    Když zákazník žádnou objednávku nemá, vrátí found=false a prázdný seznam.

    Args:
        email: E-mail zákazníka, například jan.testovaci@example.com.
    """
    return lookup_orders_by_email(email)


def main() -> None:
    sys.stderr.reconfigure(encoding="utf-8")  # Windows konzole jinak píše v cp1250
    if not DB_PATH.is_file():
        print(
            f"orders MCP: databáze {DB_PATH} neexistuje. Spusť: uv run python scripts/seed_data.py",
            file=sys.stderr,
        )
        sys.exit(1)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
