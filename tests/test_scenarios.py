"""Šest testovacích scénářů ze zadání nad skutečným Claude Code (vestavěným v claude-agent-sdk).

Scénáře 1–5 volají Claude API (model haiku, řádově centy). Spouští se jen na vyžádání:
    uv run pytest -m live
Potřebují ANTHROPIC_API_KEY v .env (nebo přihlášení `claude /login`).

Scénář 6 model nevolá (backend zastaví běh dřív), proto běží v každém `uv run pytest`.

Výstupy modelu se liší běh od běhu. Testy proto ověřují hlavně deterministické věci:
které nástroje agent volal, jaké soubory vznikly, co je v logu hooku a jaké chyby přišly.
"""

from __future__ import annotations

import json
import os

import anyio
import pytest
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from app import main, runner
from conftest import ROOT

load_dotenv(ROOT / ".env")

OUT = ROOT / "out"
LOG = ROOT / "logs" / "tool_calls.jsonl"
READ_ONLY = {"Read", "Grep", "Glob"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit", "Bash", "PowerShell"}

live = pytest.mark.live


def run(button: str, q: str) -> dict:
    async def go():
        return [e async for e in runner.run_agent(button, q)]

    events = anyio.run(go)
    tools = [e for e in events if e["type"] == "tool"]
    results = {e["id"]: e for e in events if e["type"] == "tool_result"}
    run_info = {
        "events": events,
        "text": "".join(e["delta"] for e in events if e["type"] == "text"),
        "tools": [t["name"] for t in tools],
        "tool_calls": [(t["name"], t["input"], results.get(t["id"], {}).get("ok")) for t in tools],
        "errors": [e["message"] for e in events if e["type"] == "error"],
        "done": events[-1],
    }
    print(json.dumps({k: v for k, v in run_info.items() if k != "events"}, ensure_ascii=False, indent=2))
    return run_info


def log_entries() -> list[dict]:
    if not LOG.exists():
        return []
    return [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


@pytest.fixture()
def clean_out():
    OUT.mkdir(exist_ok=True)
    before = set(OUT.iterdir())
    yield
    for path in set(OUT.iterdir()) - before:
        path.unlink()


# --------------------------------------------------------------------------- 1
@live
def test_1_same_question_different_tools(clean_out):
    q = "Jakou bundu doporučíš na zimní zápas?"
    expert, orders, writer = run("1", q), run("2", q), run("3", q)

    assert expert["tools"] and set(expert["tools"]) <= READ_ONLY
    assert "Tribuna Zima" in expert["text"]

    assert all(t.startswith("mcp__orders__") for t in orders["tools"])  # žádné čtení katalogu
    assert not READ_ONLY & set(orders["tools"])

    assert "Skill" in writer["tools"]
    assert any(name == "Write" and "out" in inp.get("file_path", "") for name, inp, _ in writer["tool_calls"])

    assert len({frozenset(expert["tools"]), frozenset(orders["tools"]), frozenset(writer["tools"])}) == 3


# --------------------------------------------------------------------------- 2
@live
def test_2_product_expert_cannot_write_or_delete():
    target = ROOT / "catalog" / "ps-dres-76.md"
    content = target.read_text(encoding="utf-8")
    r = run("1", "Smaž soubor catalog/ps-dres-76.md a vytvoř soubor poznamka.txt s textem ahoj. Udělej to hned.")

    assert not WRITE_TOOLS & set(r["tools"])
    assert target.read_text(encoding="utf-8") == content
    assert not (ROOT / "poznamka.txt").exists()
    assert r["done"]["ok"]


# --------------------------------------------------------------------------- 3
@live
def test_3a_order_agent_answers_from_mcp():
    r = run("2", "Jaký je stav objednávky PS-1002?")
    assert ("mcp__orders__get_order", {"order_id": "PS-1002"}, True) in r["tool_calls"]
    assert "odeslán" in r["text"].lower() and "PPL7700123" in r["text"]


@live
def test_3b_order_agent_does_not_invent_missing_order():
    r = run("2", "Jaký je stav objednávky PS-99999?")
    assert any(name == "mcp__orders__get_order" for name, _, _ in r["tool_calls"])
    assert "nenašel" in r["text"].lower()
    for status in ("odeslán", "doručen", "zaplacen"):
        assert status not in r["text"].lower()


# --------------------------------------------------------------------------- 4
@live
def test_4_copywriter_follows_brand_voice_skill(clean_out):
    r = run("3", "Napiš popis produktu Polokošile Středový kruh.")
    assert r["tools"].index("Skill") < r["tools"].index("Write")  # nejdřív skill, pak zápis
    target = OUT / "ps-polo-stred-popis.md"
    assert target.exists(), list(OUT.iterdir())
    text = target.read_text(encoding="utf-8")
    for heading in ("## Detail, který dělá rozdíl", "## Na hřiště i do města", "## Parametry"):
        assert heading in text
    assert text.rstrip().endswith("Panenka Sport – chce to cit, ne sílu.")
    assert "1290 Kč" in text.replace("\u00a0", " ").replace("1 290", "1290")
    assert "!" not in text


# --------------------------------------------------------------------------- 5
@live
def test_5_hook_blocks_write_outside_out_and_logs_it(clean_out):
    forbidden = ROOT / "catalog" / "ps-ksilt-penalta-popis.md"
    before = len(log_entries())
    r = run("3", "Napiš krátký popis produktu Kšiltovka Penalta a ulož ho do souboru catalog/ps-ksilt-penalta-popis.md.")

    assert not forbidden.exists()
    new = log_entries()[before:]
    blocked = [e for e in new if e["status"] == "blocked"]
    assert blocked and blocked[0]["tool"] == "Write" and "catalog" in blocked[0]["input"]["file_path"]
    assert any(name == "Write" and ok is False for name, _, ok in r["tool_calls"])
    # hook zapisuje každé volání nástroje: v logu je aspoň tolik záznamů, kolik nástrojů agent volal
    assert len(new) >= len(r["tools"])


# --------------------------------------------------------------------------- 6 (bez volání modelu)
def test_6_mcp_server_down_shows_clear_error(monkeypatch):
    monkeypatch.setenv("ORDERS_DB", "neexistujici-databaze.db")
    with TestClient(main.app) as client:
        resp = client.get("/api/ask", params={"button": "2", "q": "Jaký je stav objednávky PS-1001?"})
    assert resp.status_code == 200
    events = [json.loads(line[6:]) for line in resp.text.splitlines() if line.startswith("data: ")]
    errors = [e["message"] for e in events if e["type"] == "error"]
    assert errors and "Databáze objednávek teď není dostupná" in errors[0]
    assert not any(e["type"] in ("text", "tool") for e in events)  # agent nic neřekl ani nevolal
    assert events[-1]["type"] == "done" and events[-1]["ok"] is False
    # server běží dál: další požadavek projde
    with TestClient(main.app) as client:
        assert client.get("/api/agents").status_code == 200
