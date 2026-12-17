import sys
from pathlib import Path

# Windows konzole používá cp1250 a neumí např. „−“ → výpisy testů v UTF-8
for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
for sub in ("", "scripts", "mcp_server"):
    path = str(ROOT / sub)
    if path not in sys.path:
        sys.path.insert(0, path)
