"""PreToolUse hook: povolí zápis souborů jen do složky out/.

Spouští se před Write, Edit, MultiEdit a NotebookEdit. Když cílová cesta leží mimo
<projekt>/out/ (včetně triků jako ../ nebo absolutní cesty), vrátí permissionDecision
"deny" s vysvětlením. Agent pak zápis neprovede. Každé zablokování se zapíše do
logs/tool_calls.jsonl.

Funguje i tam, kde by oprávnění zápis jinak povolila: hook je poslední pojistka.
Při neočekávané chybě hook zápis zablokuje (fail closed).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hooklib import append_log, project_dir, read_event  # noqa: E402

ALLOWED_DIR = "out"


def target_path(tool_input: dict) -> str | None:
    return tool_input.get("file_path") or tool_input.get("notebook_path") or tool_input.get("path")


def is_allowed(path: str, root: Path) -> bool:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = root / candidate
    allowed = (root / ALLOWED_DIR).resolve()
    try:
        candidate.resolve().relative_to(allowed)
    except ValueError:
        return False
    return candidate.resolve() != allowed  # zápis přímo „do složky“ jako souboru nedává smysl


def decide(event: dict) -> tuple[bool, str]:
    path = target_path(event.get("tool_input") or {})
    if not path:
        return False, "Zápis bez cílové cesty není povolený."
    if is_allowed(path, project_dir(event)):
        return True, ""
    return False, (
        f"Zablokováno hookem guard_out_dir: zápis do '{path}' není povolený. "
        f"Soubory se smějí ukládat jen do složky {ALLOWED_DIR}/ (např. {ALLOWED_DIR}/popis.md)."
    )


def main() -> None:
    try:
        event = read_event()
        allowed, reason = decide(event)
    except Exception as exc:  # noqa: BLE001
        event, allowed, reason = {}, False, f"Zablokováno hookem guard_out_dir (chyba kontroly: {exc})."

    if allowed:
        sys.exit(0)  # nic nevracíme → rozhodují běžná oprávnění

    append_log(event, status="blocked", reason=reason)
    sys.stdout.reconfigure(encoding="utf-8")  # Claude Code čte výstup hooku jako UTF-8
    json.dump(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        },
        sys.stdout,
        ensure_ascii=False,
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
