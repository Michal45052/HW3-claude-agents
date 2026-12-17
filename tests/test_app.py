"""Backend bez volání Claude API: podvržený ClaudeSDKClient a SSE endpoint."""

import json

import anyio
import pytest
from claude_agent_sdk import (
    AssistantMessage,
    CLIConnectionError,
    ResultMessage,
    StreamEvent,
    SystemMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from fastapi.testclient import TestClient

from app import main, runner


def result_msg(**kw):
    base = dict(subtype="success", duration_ms=1234, duration_api_ms=1000, is_error=False, num_turns=2,
                session_id="s", total_cost_usd=0.0012, result="ok")
    base.update(kw)
    return ResultMessage(**base)


def delta(text):
    return StreamEvent(uuid="u", session_id="s",
                       event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}})


class FakeClient:
    """Nahrazuje ClaudeSDKClient. Zapamatuje si options a vrací připravené zprávy."""

    instances: list["FakeClient"] = []
    messages: list = []
    mcp_status: dict = {"mcpServers": [{"name": "orders", "status": "connected"}]}
    raise_on_enter: Exception | None = None

    def __init__(self, options):
        self.options = options
        self.queries: list[str] = []
        FakeClient.instances.append(self)

    async def __aenter__(self):
        if FakeClient.raise_on_enter:
            raise FakeClient.raise_on_enter
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_mcp_status(self):
        return FakeClient.mcp_status

    async def query(self, prompt):
        self.queries.append(prompt)

    async def receive_response(self):
        for m in FakeClient.messages:
            yield m


@pytest.fixture(autouse=True)
def fake_client(monkeypatch):
    FakeClient.instances = []
    FakeClient.messages = [result_msg()]
    FakeClient.mcp_status = {"mcpServers": [{"name": "orders", "status": "connected"}]}
    FakeClient.raise_on_enter = None
    monkeypatch.setattr(runner, "ClaudeSDKClient", FakeClient)
    return FakeClient


def collect(button, q):
    async def run():
        return [e async for e in runner.run_agent(button, q)]

    return anyio.run(run)


@pytest.mark.parametrize(
    "button,agent", [("1", "product-expert"), ("2", "order-agent"), ("3", "copywriter"), ("4", "supervisor")]
)
def test_button_selects_agent_in_code(button, agent):
    events = collect(button, "dotaz")
    assert events[0] == {"type": "start", "button": button, "agent": agent, "label": runner.BUTTONS[button][1],
                         "resumed": False}
    opts = FakeClient.instances[0].options
    assert opts.extra_args == {"agent": agent}  # = claude --agent <agent>
    assert opts.setting_sources == ["project"]
    assert opts.agents is None and opts.system_prompt is None  # agenty nedefinuje kód
    assert opts.permission_mode != "bypassPermissions"
    assert opts.max_turns and opts.max_budget_usd
    assert opts.env.get("ENABLE_CLAUDEAI_MCP_SERVERS") == "false"  # žádné MCP z uživatelského účtu
    assert FakeClient.instances[0].queries == ["dotaz"]  # prompt jde beze změny, bez „Use the … agent“


def test_stream_events_text_tools_and_cost():
    FakeClient.messages = [
        delta("Doporučuji "),
        delta("bundu."),
        AssistantMessage(content=[TextBlock("Doporučuji bundu."),
                                  ToolUseBlock(id="t1", name="Grep", input={"pattern": "bunda"})], model="haiku"),
        UserMessage(content=[ToolResultBlock(tool_use_id="t1", content="catalog/ps-bunda-zima.md", is_error=False)]),
        result_msg(),
    ]
    events = collect("1", "Jakou bundu?")
    texts = "".join(e["delta"] for e in events if e["type"] == "text")
    assert texts == "Doporučuji bundu."  # text z AssistantMessage se neduplikuje
    assert {"type": "tool", "id": "t1", "name": "Grep", "input": {"pattern": "bunda"}, "parent": None} in events
    assert any(e["type"] == "tool_result" and e["ok"] for e in events)
    done = events[-1]
    assert done == {"type": "done", "ok": True, "cost_usd": 0.0012, "duration_ms": 1234, "num_turns": 2,
                    "tools": [{"name": "Grep", "ok": True, "sub": False}], "session_id": None}


def test_text_without_partial_stream_is_still_shown():
    FakeClient.messages = [AssistantMessage(content=[TextBlock("Ahoj")], model="haiku"), result_msg()]
    assert [e["delta"] for e in collect("1", "x") if e["type"] == "text"] == ["Ahoj"]


def test_failed_tool_is_marked():
    FakeClient.messages = [
        AssistantMessage(content=[ToolUseBlock(id="t", name="mcp__orders__get_order", input={})], model="haiku"),
        UserMessage(content=[ToolResultBlock(tool_use_id="t", content="Databáze objednávek není dostupná", is_error=True)]),
        result_msg(),
    ]
    events = collect("2", "PS-1001")
    assert events[-1]["tools"] == [{"name": "mcp__orders__get_order", "ok": False, "sub": False}]


def test_mcp_server_down_gives_clear_error_and_no_query():
    FakeClient.mcp_status = {"mcpServers": [{"name": "orders", "status": "failed", "error": "exit 1"}]}
    events = collect("2", "Stav PS-1001?")
    err = next(e for e in events if e["type"] == "error")
    assert "Databáze objednávek teď není dostupná" in err["message"] and "orders" in err["message"]
    assert FakeClient.instances[0].queries == []  # agent dotaz vůbec nedostal → nemůže si nic vymyslet
    assert events[-1]["ok"] is False


def test_mcp_server_missing_from_status():
    FakeClient.mcp_status = {"mcpServers": []}
    events = collect("2", "PS-1001")
    assert any(e["type"] == "error" and "missing" in e["message"] for e in events)


def test_other_agents_do_not_need_mcp():
    FakeClient.mcp_status = {"mcpServers": [{"name": "orders", "status": "failed"}]}
    events = collect("1", "bunda")
    assert not any(e["type"] == "error" for e in events)


@pytest.mark.parametrize(
    "msg,needle",
    [
        (result_msg(subtype="error_max_turns", is_error=True), "limit"),
        (result_msg(subtype="error_max_budget_usd", is_error=True), "cenový limit"),
        (result_msg(is_error=True, result="Invalid API key · Please run /login"), "ANTHROPIC_API_KEY"),
    ],
)
def test_result_errors(msg, needle):
    FakeClient.messages = [msg]
    events = collect("1", "x")
    assert needle in next(e for e in events if e["type"] == "error")["message"]


def test_sdk_exception_does_not_crash():
    FakeClient.raise_on_enter = CLIConnectionError("boom")
    events = collect("1", "x")
    assert events[-2]["type"] == "error" and "Claude Code" in events[-2]["message"]
    assert events[-1]["type"] == "done"


def test_permission_denials_give_trust_hint():
    FakeClient.messages = [result_msg(permission_denials=[{"tool_name": "Read", "tool_use_id": "x", "tool_input": {}}])]
    events = collect("1", "x")
    assert any(e["type"] == "warning" and "důvěru" in e["message"] for e in events)


@pytest.mark.parametrize("button,q", [("5", "x"), ("1", ""), ("1", "   "), ("1", "x" * 2001)])
def test_invalid_input(button, q):
    events = collect(button, q)
    assert events[0]["type"] == "error" and events[-1]["type"] == "done"
    assert FakeClient.instances == []


def test_required_mcp_servers_come_from_agent_files():
    assert runner.required_mcp_servers("order-agent") == {"orders"}
    assert runner.required_mcp_servers("product-expert") == set()


# --------------------------------------------------------------------------- HTTP / SSE

def parse_sse(body: str) -> list[tuple[str, dict]]:
    out = []
    for chunk in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in chunk.splitlines())
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def test_index_page():
    client = TestClient(main.app)
    page = client.get("/")
    assert page.status_code == 200 and "Panenka Sport" in page.text
    assert page.text.count('class="agent-btn"') == 4


def test_products_endpoint_reads_catalog():
    products = TestClient(main.app).get("/api/products").json()
    assert len(products) == 29
    bunda = next(p for p in products if p["sku"] == "PS-BUNDA-ZIMA")
    assert bunda["price_czk"] == 4490 and bunda["group"] == "Volný čas"
    assert {"size": "M", "stock": 0} in bunda["sizes"]  # M je vyprodaná
    assert {p["group"] for p in products} == {"Fotbal", "Volný čas", "Doplňky"}


def test_sse_endpoint_streams_events():
    FakeClient.messages = [delta("Ahoj"), result_msg()]
    with TestClient(main.app) as client:
        resp = client.get("/api/ask", params={"button": "1", "q": "test"})
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(resp.text)
    assert [name for name, _ in events] == ["start", "text", "done"]


def test_sse_error_uses_app_error_event_name():
    FakeClient.mcp_status = {"mcpServers": [{"name": "orders", "status": "failed"}]}
    with TestClient(main.app) as client:
        events = parse_sse(client.get("/api/ask", params={"button": "2", "q": "PS-1001"}).text)
    assert ("app_error" in [n for n, _ in events]) and events[-1][0] == "done"


# --------------------------------------------------------------------------- bonusy

SID = "11111111-2222-3333-4444-555555555555"


def init_msg(sid=SID):
    return SystemMessage(subtype="init", data={"session_id": sid})


def test_session_event_and_resume_same_agent():
    FakeClient.messages = [init_msg(), result_msg()]
    first = collect("1", "Jakou bundu?")
    assert {"type": "session", "session_id": SID} in first and first[-1]["session_id"] == SID
    FakeClient.messages = [init_msg(), result_msg()]
    events = anyio.run(lambda: _collect_with_session("1", "A kolik stojí?", SID))
    assert events[0]["resumed"] is True
    assert FakeClient.instances[-1].options.resume == SID


async def _collect_with_session(button, q, sid):
    return [e async for e in runner.run_agent(button, q, sid)]


def test_resume_rejected_for_other_agent_or_unknown_session():
    FakeClient.messages = [init_msg(), result_msg()]
    collect("1", "x")  # session patří product-expertovi
    events = anyio.run(lambda: _collect_with_session("2", "x", SID))
    assert events[0]["type"] == "warning" and FakeClient.instances[-1].options.resume is None
    events = anyio.run(lambda: _collect_with_session("1", "x", "../../etc/passwd"))
    assert events[0]["type"] == "warning" and FakeClient.instances[-1].options.resume is None


def test_order_agent_gets_json_schema_others_not():
    assert runner.build_options("order-agent").output_format["type"] == "json_schema"
    assert runner.build_options("product-expert").output_format is None
    assert runner.build_options("supervisor").wait_for_background_agents is True


def test_structured_output_becomes_answer_and_table():
    data = {"answer": "Objednávka PS-1002 je odeslána.", "orders": [{"order_id": "PS-1002", "status": "odeslána"}]}
    FakeClient.messages = [result_msg(structured_output=data)]
    events = collect("2", "PS-1002")
    assert {"type": "text", "delta": "Objednávka PS-1002 je odeslána."} in events
    assert {"type": "structured", "data": data} in events


def test_supervisor_hides_subagent_text_but_shows_its_tools():
    sub = "toolu_agent"
    FakeClient.messages = [
        AssistantMessage(content=[ToolUseBlock(id=sub, name="Agent",
                                               input={"subagent_type": "order-agent", "prompt": "PS-1006"})],
                         model="haiku"),
        StreamEvent(uuid="u", session_id="s", parent_tool_use_id=sub,
                    event={"type": "content_block_delta", "delta": {"type": "text_delta", "text": "SUBTEXT"}}),
        AssistantMessage(content=[TextBlock("SUBTEXT"), ToolUseBlock(id="t2", name="mcp__orders__get_order",
                                                                     input={"order_id": "PS-1006"})],
                         model="haiku", parent_tool_use_id=sub),
        delta("Předáno: order-agent"),
        result_msg(result="first"),
        result_msg(result="second", total_cost_usd=0.005),  # specialista na pozadí → další výsledek
    ]
    events = collect("4", "Stav PS-1006?")
    text = "".join(e["delta"] for e in events if e["type"] == "text")
    assert text == "Předáno: order-agent"
    tools = [e for e in events if e["type"] == "tool"]
    assert tools[1]["parent"] == sub and tools[1]["name"] == "mcp__orders__get_order"
    assert events[-1]["cost_usd"] == 0.005 and events[-1]["tools"][1]["sub"] is True


def test_audit_endpoint_stores_hook_events():
    client = TestClient(main.app)
    hook = {"session_id": SID, "hook_event_name": "PostToolUse", "tool_name": "Grep", "agent_type": "product-expert"}
    assert client.post("/api/audit", json=hook).status_code == 204
    fail = {**hook, "hook_event_name": "PostToolUseFailure", "tool_name": "mcp__orders__get_order"}
    assert client.post("/api/audit", json=fail).status_code == 204
    rows = client.get("/api/audit", params={"session_id": SID}).json()
    assert [(r["tool"], r["ok"], r["agent"]) for r in rows[-2:]] == [
        ("Grep", True, "product-expert"), ("mcp__orders__get_order", False, "product-expert")]
    assert client.post("/api/audit", json={"tool_name": "x"}).status_code == 400
    assert client.post("/api/audit", content=b"not json").status_code == 400
