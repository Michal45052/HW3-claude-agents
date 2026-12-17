"""Společné funkce hooků. Jen standardní knihovna, aby hooky běžely bez instalace."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

MAX_VALUE_LEN = 300


def read_event() -> dict:
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    return json.loads(raw) if raw.strip() else {}


def project_dir(event: dict) -> Path:
    base = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()
    return Path(base).resolve()


def _shorten(value):
    if isinstance(value, str) and len(value) > MAX_VALUE_LEN:
        return value[:MAX_VALUE_LEN] + f"… (+{len(value) - MAX_VALUE_LEN} znaků)"
    if isinstance(value, dict):
        return {k: _shorten(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shorten(v) for v in value[:20]]
    return value


def append_log(event: dict, **extra) -> None:
    """Zapíše jeden řádek JSON do logs/tool_calls.jsonl. Chyba logu nikdy neshodí agenta."""
    try:
        log_dir = project_dir(event) / "logs"
        log_dir.mkdir(exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event.get("hook_event_name"),
            "session_id": event.get("session_id"),
            "agent": event.get("agent_type"),
            "tool": event.get("tool_name"),
            "input": _shorten(event.get("tool_input")),
            **extra,
        }
        with (log_dir / "tool_calls.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001 – log je doplněk, ne podmínka běhu
        print(f"log_tool_call: nelze zapsat log: {exc}", file=sys.stderr)
