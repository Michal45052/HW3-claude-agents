"""FastAPI backend: stránka s formulářem a SSE endpoint, který streamuje odpověď agenta.

Spuštění:
    uv run uvicorn app.main:app --port 8000
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import AsyncIterator
from pathlib import Path

import anyio
from dotenv import load_dotenv
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse, StreamingResponse

from app import runner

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


@app.get("/api/agents")
def agents() -> list[dict]:
    return [{"button": b, "agent": a, "label": label} for b, (a, label) in runner.BUTTONS.items()]


async def event_stream(button: str, q: str) -> AsyncIterator[str]:
    try:
        _slots.acquire_nowait()
    except anyio.WouldBlock:
        yield sse({"type": "error", "message": "Server právě obsluhuje jiné dotazy. Zkuste to prosím za chvíli."})
        yield sse({"type": "done", "ok": False, "tools": []})
        return
    try:
        async for event in runner.run_agent(button, q):
            yield sse(event)
    except Exception:  # noqa: BLE001 – poslední pojistka, run_agent by neměl nic vyhodit
        log.exception("stream failed")
        yield sse({"type": "error", "message": "Neočekávaná chyba serveru."})
        yield sse({"type": "done", "ok": False, "tools": []})
    finally:
        _slots.release()


@app.get("/api/ask")
async def ask(
    button: str = Query(..., description="Číslo tlačítka 1–3"),
    q: str = Query(..., description="Dotaz uživatele"),
) -> StreamingResponse:
    return StreamingResponse(
        event_stream(button, q),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
