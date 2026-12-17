"""Spouštění agentů z .claude/agents přes Claude Agent SDK.

Kód agenty NEdefinuje (žádné agents=, žádný system_prompt). Jen podle tlačítka vybere
název agenta a předá ho Claude Code přepínačem --agent, stejně jako `claude --agent <název>`.
Prompt, nástroje a model si Claude Code načte ze souboru .claude/agents/<název>.md.

run_agent() je async generátor událostí pro UI:
    start        {button, agent, label}
    text         {delta}                       průběžný text odpovědi
    tool         {id, name, input}             agent zavolal nástroj
    tool_result  {id, ok, summary}             výsledek nástroje (ok / chyba)
    warning      {message}                     upozornění (např. nástroj zamítnutý oprávněním)
    error        {message}                     srozumitelná chyba pro uživatele
    done         {ok, cost_usd, duration_ms, num_turns, tools}
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import anyio
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    CLIConnectionError,
    CLINotFoundError,
    ClaudeSDKError,
    ProcessError,
    ResultMessage,
    StreamEvent,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)

log = logging.getLogger("runner")

ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = ROOT / ".claude" / "agents"

# Pevné mapování tlačítko → agent. O agentovi rozhoduje tenhle slovník, ne model.
BUTTONS: dict[str, tuple[str, str]] = {
    "1": ("product-expert", "Produktový poradce"),
    "2": ("order-agent", "Objednávky"),
    "3": ("copywriter", "Copywriter"),
}

# Limity každého spuštění
MAX_TURNS = int(os.environ.get("AGENT_MAX_TURNS", "12"))
MAX_BUDGET_USD = float(os.environ.get("AGENT_MAX_BUDGET_USD", "0.30"))
RUN_TIMEOUT_S = float(os.environ.get("AGENT_TIMEOUT_S", "180"))
MCP_WAIT_S = float(os.environ.get("MCP_WAIT_S", "20"))
MAX_QUERY_CHARS = 2000


@dataclass
class AgentError(Exception):
    message: str


def build_options(agent: str) -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        cwd=str(ROOT),
        setting_sources=["project"],  # jen .claude/settings.json + .mcp.json, nic z ~/.claude
        extra_args={"agent": agent},  # = claude --agent <agent>
        max_turns=MAX_TURNS,
        max_budget_usd=MAX_BUDGET_USD,
        include_partial_messages=True,  # průběžné textové delty pro streaming
        # Konektory z claude.ai účtu nejsou nastavení projektu → vypnout, ať se aplikace chová všude stejně.
        env={"ENABLE_CLAUDEAI_MCP_SERVERS": "false"},
        stderr=lambda line: log.debug("[claude] %s", line),
    )


def required_mcp_servers(agent: str) -> set[str]:
    """Z `tools:` v souboru agenta vyčte, které MCP servery agent potřebuje (mcp__<server>__…)."""
    path = AGENTS_DIR / f"{agent}.md"
    text = path.read_text(encoding="utf-8")
    match = re.search(r"^---\s*$(.*?)^---\s*$", text, re.S | re.M)
    front = match.group(1) if match else ""
    tools_line = re.search(r"^tools:\s*(.+)$", front, re.M)
    tools = tools_line.group(1) if tools_line else ""
    return set(re.findall(r"mcp__([A-Za-z0-9_-]+?)__", tools))


async def ensure_mcp_ready(client: ClaudeSDKClient, servers: set[str]) -> None:
    """Počká, až se MCP servery připojí. Když server neběží, vyhodí AgentError."""
    if not servers:
        return
    deadline = time.monotonic() + MCP_WAIT_S
    while True:
        status = await client.get_mcp_status()
        by_name = {s.get("name"): s for s in status.get("mcpServers", [])}
        pending = []
        for name in sorted(servers):
            info = by_name.get(name)
            state = info.get("status") if info else "missing"
            if state == "connected":
                continue
            if state in ("pending",):
                pending.append(name)
                continue
            raise AgentError(
                f"Databáze objednávek teď není dostupná: MCP server „{name}“ neběží (stav: {state}). "
                "Agent proto nemůže odpovědět. Zkuste to prosím později. "
                "Správce: zkontrolujte, že existuje data/orders.db (uv run python scripts/seed_data.py)."
            )
        if not pending:
            return
        if time.monotonic() > deadline:
            raise AgentError(f"MCP server „{', '.join(pending)}“ se nestihl spustit. Zkuste to prosím znovu.")
        await anyio.sleep(0.3)


def _summarize(content: Any, limit: int = 300) -> str:
    if isinstance(content, list):
        parts = [c.get("text", "") if isinstance(c, dict) else str(c) for c in content]
        content = " ".join(parts)
    text = str(content or "").strip()
    return text if len(text) <= limit else text[:limit] + "…"


RESULT_ERRORS = {
    "error_max_turns": f"Agent překročil limit {MAX_TURNS} kroků a byl zastaven.",
    "error_max_budget_usd": f"Agent překročil cenový limit {MAX_BUDGET_USD:.2f} USD a byl zastaven.",
    "error_during_execution": "Při běhu agenta nastala chyba.",
}


def _result_error(msg: ResultMessage) -> str | None:
    if msg.subtype in RESULT_ERRORS:
        return RESULT_ERRORS[msg.subtype]
    if not msg.is_error:
        return None
    detail = (msg.result or " ".join(msg.errors or [])).strip()
    if msg.api_error_status in (401, 403) or re.search(r"api key|authenticat|/login", detail, re.I):
        return "Chybí nebo je neplatný ANTHROPIC_API_KEY. Doplňte ho do souboru .env a restartujte aplikaci."
    if msg.api_error_status in (429, 529):
        return "Claude API je teď přetížené nebo byl překročen limit. Zkuste to prosím za chvíli."
    return f"Agent skončil chybou: {detail[:300] or msg.subtype}"


def _denied_tools(result: ResultMessage | None) -> list[str]:
    names = []
    for d in (result.permission_denials or []) if result else []:
        name = d.get("tool_name") if isinstance(d, dict) else getattr(d, "tool_name", None)
        if name and name not in names:
            names.append(name)
    return names


async def run_agent(button: str, query: str) -> AsyncIterator[dict]:
    """Spustí agenta podle tlačítka a průběžně vrací události pro UI. Nikdy nevyhodí výjimku."""
    if button not in BUTTONS:
        yield {"type": "error", "message": "Neznámé tlačítko."}
        yield {"type": "done", "ok": False, "tools": []}
        return
    query = (query or "").strip()
    if not query:
        yield {"type": "error", "message": "Napište prosím dotaz."}
        yield {"type": "done", "ok": False, "tools": []}
        return
    if len(query) > MAX_QUERY_CHARS:
        yield {"type": "error", "message": f"Dotaz je příliš dlouhý (max {MAX_QUERY_CHARS} znaků)."}
        yield {"type": "done", "ok": False, "tools": []}
        return

    agent, label = BUTTONS[button]
    yield {"type": "start", "button": button, "agent": agent, "label": label}

    tools: list[dict] = []
    tools_by_id: dict[str, dict] = {}
    result: ResultMessage | None = None
    streamed_text = False  # přišly delty textu od poslední AssistantMessage?
    error: str | None = None

    try:
        with anyio.fail_after(RUN_TIMEOUT_S):
            async with ClaudeSDKClient(options=build_options(agent)) as client:
                await ensure_mcp_ready(client, required_mcp_servers(agent))
                await client.query(query)
                async for msg in client.receive_response():
                    if isinstance(msg, StreamEvent):
                        ev = msg.event
                        if ev.get("type") == "content_block_delta" and ev.get("delta", {}).get("type") == "text_delta":
                            streamed_text = True
                            yield {"type": "text", "delta": ev["delta"]["text"]}
                    elif isinstance(msg, AssistantMessage):
                        for block in msg.content:
                            if isinstance(block, ToolUseBlock):
                                entry = {"id": block.id, "name": block.name, "input": block.input, "ok": None}
                                tools.append(entry)
                                tools_by_id[block.id] = entry
                                yield {"type": "tool", "id": block.id, "name": block.name, "input": block.input}
                            elif isinstance(block, TextBlock) and not streamed_text:
                                yield {"type": "text", "delta": block.text}
                        streamed_text = False
                    elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                        for block in msg.content:
                            if isinstance(block, ToolResultBlock):
                                ok = not block.is_error
                                if block.tool_use_id in tools_by_id:
                                    tools_by_id[block.tool_use_id]["ok"] = ok
                                yield {
                                    "type": "tool_result",
                                    "id": block.tool_use_id,
                                    "ok": ok,
                                    "summary": _summarize(block.content),
                                }
                    elif isinstance(msg, ResultMessage):
                        result = msg
                        error = _result_error(msg)
    except AgentError as exc:
        error = exc.message
    except TimeoutError:
        error = f"Agent neodpověděl do {int(RUN_TIMEOUT_S)} s a byl zastaven."
    except CLINotFoundError:
        error = "Nenalezen Claude Code (součást claude-agent-sdk). Spusťte `uv sync`."
    except (CLIConnectionError, ProcessError) as exc:
        log.exception("Claude Code process failed")
        error = f"Spojení s Claude Code selhalo: {_summarize(str(exc), 200)}"
    except ClaudeSDKError as exc:
        log.exception("SDK error")
        error = f"Chyba Claude Agent SDK: {_summarize(str(exc), 200)}"
    except Exception as exc:  # noqa: BLE001 – UI musí dostat zprávu, server nesmí spadnout
        log.exception("Unexpected error")
        error = f"Neočekávaná chyba: {type(exc).__name__}"

    denied = _denied_tools(result)
    if denied:
        yield {
            "type": "warning",
            "message": (
                f"Oprávnění zamítla nástroje: {', '.join(denied)}. Pokud jde o nástroj povolený "
                "v .claude/settings.json, otevřete složku projektu jednou v `claude` a potvrďte důvěru."
            ),
        }
    if error:
        yield {"type": "error", "message": error}
    yield {
        "type": "done",
        "ok": error is None,
        "cost_usd": result.total_cost_usd if result else None,
        "duration_ms": result.duration_ms if result else None,
        "num_turns": result.num_turns if result else None,
        "tools": [{"name": t["name"], "ok": t["ok"]} for t in tools],
    }
