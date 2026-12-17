"""PostToolUse / PostToolUseFailure hook: zapíše každé volání nástroje do logs/tool_calls.jsonl.

Jeden řádek = jedno volání: čas, agent, nástroj, zkrácený vstup a výsledek (ok / error).
Hook nikdy nic neblokuje a jeho chyba nesmí zastavit agenta.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _hooklib import append_log, read_event  # noqa: E402


def main() -> None:
    try:
        event = read_event()
        if event.get("hook_event_name") == "PostToolUseFailure":
            append_log(event, status="error", error=str(event.get("error", ""))[:300])
        else:
            append_log(event, status="ok")
    except Exception as exc:  # noqa: BLE001
        print(f"log_tool_call: {exc}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
