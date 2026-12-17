"""FastAPI backend: stránka s formulářem a SSE endpoint, který streamuje odpověď agenta.

Spuštění:
    uv run uvicorn app.main:app --port 8000
"""

from __future__ import annotations

import json
import logging
import os
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path

import anyio
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from app import catalog, runner

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")  # ANTHROPIC_API_KEY jen z .env / prostředí, nikdy z kódu

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
log = logging.getLogger("app")

MAX_CONCURRENT_RUNS = int(os.environ.get("MAX_CONCURRENT_RUNS", "3"))
_slots = anyio.Semaphore(MAX_CONCURRENT_RUNS)

app = FastAPI(title="Panenka Sport – AI agenti")


def sse(event: dict) -> str:
    # "error" je v EventSource vyhrazená událost pro výpadek spojení → posíláme ji jako "app_error"
    name = "app_error" if event["type"] == "error" else event["type"]
    return f"event: {name}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(ROOT / "app" / "static" / "index.html")


@app.get("/api/products")
def products() -> list[dict]:
    # Výloha e-shopu: jen čte catalog/*.md, agenti si katalog čtou sami svými nástroji
    return catalog.load_products()


@app.get("/api/agents")
def agents() -> list[dict]:
    return [{"button": b, "agent": a, "label": label} for b, (a, label) in runner.BUTTONS.items()]


async def event_stream(button: str, q: str, session: str | None = None) -> AsyncIterator[str]:
    try:
        _slots.acquire_nowait()
    except anyio.WouldBlock:
        yield sse({"type": "error", "message": "Server právě obsluhuje jiné dotazy. Zkuste to prosím za chvíli."})
        yield sse({"type": "done", "ok": False, "tools": []})
        return
    try:
        async for event in runner.run_agent(button, q, session):
            yield sse(event)
    except Exception:  # noqa: BLE001 – poslední pojistka, run_agent by neměl nic vyhodit
        log.exception("stream failed")
        yield sse({"type": "error", "message": "Neočekávaná chyba serveru."})
        yield sse({"type": "done", "ok": False, "tools": []})
    finally:
        _slots.release()


@app.get("/api/ask")
async def ask(
    button: str = Query(..., description="Číslo tlačítka 1–4"),
    q: str = Query(..., description="Dotaz uživatele"),
    session: str | None = Query(None, description="session_id předchozí odpovědi (pokračování konverzace)"),
) -> StreamingResponse:
    return StreamingResponse(
        event_stream(button, q, session),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# --------------------------------------------------------------------------- audit (HTTP hook)
# Claude Code posílá po každém volání nástroje JSON události na POST /api/audit
# (hook typu "http" v .claude/settings.json). UI si záznamy pro svou session načte z GET.
MAX_AUDIT_BODY = 256 * 1024
_audit: dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


@app.post("/api/audit", status_code=204)
async def audit_receive(request: Request) -> Response:
    if request.client is None or request.client.host not in _LOCAL_HOSTS:
        raise HTTPException(status_code=403, detail="Audit přijímá jen místní hook.")
    body = await request.body()
    if len(body) > MAX_AUDIT_BODY:
        raise HTTPException(status_code=413)
    try:
        event = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Neplatný JSON.") from None
    session_id = str(event.get("session_id") or "")
    if not runner.SESSION_RE.match(session_id):
        raise HTTPException(status_code=400, detail="Chybí session_id.")
    if len(_audit) > 500 and session_id not in _audit:
        _audit.pop(next(iter(_audit)))
    _audit[session_id].append(
        {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event.get("hook_event_name"),
            "agent": event.get("agent_type"),
            "tool": event.get("tool_name"),
            "ok": event.get("hook_event_name") != "PostToolUseFailure",
        }
    )
    return Response(status_code=204)


@app.get("/api/audit")
def audit_list(session_id: str = Query(...)) -> list[dict]:
    return list(_audit.get(session_id, []))
