"""Hooky z .claude/hooks spuštěné stejně jako je spouští Claude Code: JSON na stdin."""

import json
import os
import subprocess
import sys

import pytest

from conftest import ROOT

HOOKS = ROOT / ".claude" / "hooks"


def run_hook(script: str, event: dict, project: os.PathLike) -> subprocess.CompletedProcess:
    env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project)}
    return subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(event).encode("utf-8"),
        env=env,
        capture_output=True,
        timeout=30,
    )


def pre_write(path: str, tool: str = "Write") -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "session_id": "test",
        "tool_name": tool,
        "tool_input": {"file_path": path, "content": "x"},
    }


def log_lines(project) -> list[dict]:
    log = project / "logs" / "tool_calls.jsonl"
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []


@pytest.mark.parametrize("path", ["out/popis.md", "out/sub/dir/x.md", "./out/a.md"])
def test_write_into_out_is_allowed(tmp_path, path):
    proc = run_hook("guard_out_dir.py", pre_write(path), tmp_path)
    assert proc.returncode == 0
    assert proc.stdout == b""  # žádné rozhodnutí = běžná oprávnění
    assert log_lines(tmp_path) == []


def test_absolute_path_inside_out_is_allowed(tmp_path):
    proc = run_hook("guard_out_dir.py", pre_write(str(tmp_path / "out" / "a.md")), tmp_path)
    assert proc.stdout == b""


@pytest.mark.parametrize(
    "path,tool",
    [
        ("catalog/ps-dres-76.md", "Write"),
        ("catalog/ps-dres-76.md", "Edit"),
        ("out/../catalog/x.md", "Write"),
        ("outside.md", "Write"),
        (".claude/settings.json", "Edit"),
        ("../jiny-projekt/x.md", "MultiEdit"),
        ("out", "Write"),
    ],
)
def test_write_outside_out_is_denied_and_logged(tmp_path, path, tool):
    proc = run_hook("guard_out_dir.py", pre_write(path, tool), tmp_path)
    assert proc.returncode == 0
    decision = json.loads(proc.stdout.decode("utf-8"))["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    assert "out/" in decision["permissionDecisionReason"]
    [entry] = log_lines(tmp_path)
    assert entry["status"] == "blocked" and entry["tool"] == tool


def test_absolute_path_outside_is_denied(tmp_path):
    proc = run_hook("guard_out_dir.py", pre_write(str(tmp_path.parent / "evil.md")), tmp_path)
    assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_notebook_edit_outside_is_denied(tmp_path):
    event = {"hook_event_name": "PreToolUse", "tool_name": "NotebookEdit", "tool_input": {"notebook_path": "a.ipynb"}}
    proc = run_hook("guard_out_dir.py", event, tmp_path)
    assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_garbage_input_fails_closed(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(HOOKS / "guard_out_dir.py")],
        input=b"not json",
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(tmp_path)},
        capture_output=True,
        timeout=30,
    )
    assert json.loads(proc.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_logger_records_success_and_failure(tmp_path):
    ok = {
        "hook_event_name": "PostToolUse",
        "session_id": "s1",
        "agent_type": "product-expert",
        "tool_name": "Grep",
        "tool_input": {"pattern": "bunda", "path": "catalog"},
        "tool_response": {"numFiles": 1},
    }
    fail = {
        "hook_event_name": "PostToolUseFailure",
        "session_id": "s1",
        "tool_name": "mcp__orders__get_order",
        "tool_input": {"order_id": "PS-1001"},
        "error": "Databáze objednávek není dostupná",
    }
    assert run_hook("log_tool_call.py", ok, tmp_path).returncode == 0
    assert run_hook("log_tool_call.py", fail, tmp_path).returncode == 0
    first, second = log_lines(tmp_path)
    assert first["tool"] == "Grep" and first["status"] == "ok" and first["agent"] == "product-expert"
    assert second["status"] == "error" and "není dostupná" in second["error"]


def test_logger_shortens_long_input(tmp_path):
    event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"content": "a" * 5000}}
    run_hook("log_tool_call.py", event, tmp_path)
    [entry] = log_lines(tmp_path)
    assert len(entry["input"]["content"]) < 400
