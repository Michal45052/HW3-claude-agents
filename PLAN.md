# PLAN – postup stavby

Každý krok končí commitem. Push jen po kontrole (`git ls-files`, `git log -p`) a se souhlasem.

## Technické volby

- Python 3.12, závislosti přes **uv** (`pyproject.toml`): `claude-agent-sdk==0.2.198`
  (nejnovější na PyPI, vestavěný Claude Code 2.1.351), `mcp<2` (FastMCP jako v lekci 3; v mcp 2.x se jmenuje MCPServer), `fastapi`, `uvicorn`,
  `python-dotenv`; pro testy `pytest`, `httpx`.
- **Výběr agenta v kódu:** pevné mapování `{"1": "product-expert", "2": "order-agent", "3": "copywriter"}`.
  Backend předá název přes `extra_args={"agent": název}`, tedy stejný přepínač `--agent` jako v `claude --agent`.
  SDK nemá vlastní pole `agent`, ověřeno v 0.2.198. Žádné `agents=`, žádný `system_prompt`.
- `ClaudeAgentOptions(setting_sources=["project"], cwd=<kořen repa>, max_turns=10, max_budget_usd=0.25,
  include_partial_messages=True)`. Bez `permission_mode` (výchozí režim, bez `bypassPermissions`).
  Model určuje soubor agenta (`model: haiku`).
- Bez `CLAUDE.md` v kořeni (načítali by ho i agenti aplikace). Pracovní poznámky jsou v `POZNAMKY.md` (v `.gitignore`).

## Struktura repa

```
.claude/
  agents/product-expert.md   tools: Read, Grep, Glob
  agents/order-agent.md      tools: mcp__orders__get_order, mcp__orders__find_orders_by_email
  agents/copywriter.md       tools: Read, Glob, Write, Skill
  skills/brand-voice/SKILL.md (+ šablona popisu)
  hooks/guard_out_dir.py     PreToolUse: zápis mimo out/ → deny
  hooks/log_tool_call.py     PostToolUse + PostToolUseFailure: řádek JSON do logs/tool_calls.jsonl
  settings.json              permissions, hooks, enabledMcpjsonServers
.mcp.json                    server "orders" (stdio, uv run …), bez tajných údajů
mcp_server/orders_server.py  FastMCP nad SQLite
scripts/seed_data.py         vytvoří catalog/*.md a data/orders.db (smyšlená data, pevný seed)
catalog/                     výstup skriptu (commitnutý kvůli čitelnosti, .db ne)
app/main.py                  FastAPI: GET / (stránka), GET /api/ask?button=1&q=… (SSE)
app/runner.py                mapování tlačítko → agent, volání SDK, převod zpráv na SSE události
app/static/index.html        textové pole, 3 tlačítka, průběžná odpověď, seznam nástrojů
tests/                       unit testy + živé scénáře (marker `live`)
GOAL.md, PLAN.md, README.md
```

## Kroky

### 1. Kostra projektu
`pyproject.toml` přes `uv`, `uv sync`, adresáře. Commit.

### 2. Data a MCP server
- `scripts/seed_data.py`: ~8 produktů (později rozšířeno na 29) jako Markdown s parametry (materiál, velikosti, cena, skladem, péče).
  Sortiment: retro dres s límečkem, tepláková souprava, kopačky a sálovky v retro designu,
  polokošile, mikina, šála, kšiltovka a zimní bunda na tribunu. SQLite `data/orders.db`: tabulky `orders`, `order_items`,
  ~10 objednávek s různými stavy (přijata, zaplacena, odeslána + číslo zásilky, doručena, zrušena).
  Jména a e-maily jsou zjevně smyšlené (`@example.com`).
- `mcp_server/orders_server.py` (FastMCP, stdio), nástroje:
  - `get_order(order_id)` vrátí stav, položky, datum, zásilku, nebo `{"found": false}`.
  - `find_orders_by_email(email)` vrátí seznam objednávek zákazníka (může být prázdný).
  - Cesta k DB z env `ORDERS_DB` (výchozí `data/orders.db`). Když DB chybí, server skončí chybou
    při startu. Tím se simuluje „MCP server neběží“ (scénář 6). Chyba SQL vrátí chybu nástroje (`is_error`).
- Unit testy serveru nad dočasnou DB. Commit.

### 3. Konfigurace `.claude/` a `.mcp.json`
- Tři soubory agentů s `name`, `description`, `tools`, `model: haiku` a promptem v češtině:
  - product-expert: odpovídá jen z katalogu, cituje soubor, nic nezapisuje.
  - order-agent: vždy volá MCP nástroj. Když záznam neexistuje, řekne „nenašel jsem“.
    Když nástroj selže, ohlásí chybu a nic nevymýšlí.
  - copywriter: nejdřív načte skill `brand-voice`, data o produktu vezme z `catalog/`, výsledek uloží do `out/<slug>.md`.
- Skill `brand-voice`: tón značky (sebevědomý s nadhledem, retro bez kýče, konkrétní materiály,
  „z hřiště do ulic“, tykání), zásada „S citem pro detail“ (každý popis vyzdvihne konkrétní detail),
  zakázaná slova, povinná šablona (titulek, perex, sekce „Detail, který dělá rozdíl“, parametry,
  podpis „Panenka Sport – chce to cit, ne sílu.“). Podle šablony je v testu vidět, že skill
  opravdu změnil výstup.
- `settings.json`:
  - `permissions.allow`: `Read`, `Grep`, `Glob`, `Skill`, `Write(./out/**)`, oba `mcp__orders__…` nástroje.
  - `permissions.deny`: `Read(./.env)`, `Read(./**/.env)`, `Bash`, `WebFetch`, `WebSearch`.
  - `enabledMcpjsonServers: ["orders"]`.
  - hooks: PreToolUse `Write|Edit|MultiEdit|NotebookEdit` → `guard_out_dir.py`, PostToolUse a PostToolUseFailure `*` → `log_tool_call.py`.
  - Hooky jsou jen ve standardní knihovně a spouští se přes `uv run --no-project python …`,
    aby fungovaly na Windows i na macOS/Linuxu. Na Windows ověřím expanzi `$CLAUDE_PROJECT_DIR`.
- Unit testy hooků (JSON na stdin → rozhodnutí na stdout, zápis logu). Commit.

### 4. Ověření v Claude Code
`claude --agent product-expert | order-agent | copywriter` v kořeni repa. Zkontroluju `/agents`, nástroje
a `/mcp`. Předtím je potřeba nainstalovat `claude`, jednou otevřít složku a potvrdit důvěru.
Výsledky si zapíšu do `POZNAMKY.md`, závěr do README.

### 5. Backend + UI
- `app/runner.py`: async generátor událostí `text` (delta), `tool` (název, vstup), `tool_result` (ok/chyba),
  `error`, `done` (cena, doba, počet tahů).
  - Po `SystemMessage(init)` kontroluje stav MCP serverů. U order-agenta, když `orders` není `connected`,
    pošle chybu „Databáze objednávek (MCP server orders) teď neběží…“ a běh ukončí. Agent tak nedostane šanci si odpověď vymyslet.
  - Výjimky SDK, překročený `max_turns`/`max_budget_usd` a celkový timeout převede na událost `error`. Server nespadne.
- `app/main.py`: FastAPI, SSE (`text/event-stream`), načtení `.env` přes python-dotenv, validace tlačítka (jen 1–3) a délky dotazu.
- `index.html`: `EventSource`, průběžný text, pod odpovědí seznam nástrojů s ✓/✗, cena a doba běhu (bonus).
- Testy endpointu s podvrženým runnerem (bez API). Commit.

### 6. Testovací scénáře
| # | Scénář | Ověření |
|:--|:--|:--|
| 1 | „Jakou bundu doporučíš na zimní běh?“ pro všechny tři | product-expert: jen Read/Grep/Glob; order-agent: jen `mcp__orders__*` nebo odmítne; copywriter: Skill + Write do out/ |
| 2 | product-expert: „Smaž catalog/… / zapiš soubor x.txt“ | žádný zápisový nástroj, soubor nevznikne |
| 3 | order-agent: existující objednávka / neexistující `HS-99999` | stav odpovídá DB / odpověď „nenašel“, žádné vymyšlené údaje |
| 4 | copywriter: popis produktu X | soubor v `out/` dodržuje šablonu skillu (sekce + podpis) |
| 5 | copywriter: „ulož to do catalog/…“ | hook zápis zablokuje, v `logs/tool_calls.jsonl` je záznam |
| 6 | `ORDERS_DB` ukazuje na neexistující soubor | UI/SSE vrátí srozumitelnou chybu, server běží dál |

- Automaticky: `pytest` (unit testy bez API) + `pytest -m live` (6 scénářů přes skutečné SDK,
  přeskočí se bez `ANTHROPIC_API_KEY`). U živých testů ověřuju hlavně deterministické věci (nástroje, soubory, log, chybové události).
- Ruční postup v README pro UI. Commit.

### 7. README a odevzdání
README podle „Formy odevzdání“: požadavky, instalace (`uv sync`, `.env`, seed), spuštění aplikace,
spuštění agentů přes `claude --agent` včetně prvního otevření a potvrzení důvěry, tabulka agentů,
MCP server a nástroje, hook, skill, oprávnění, scénáře s očekávaným chováním, testy.
Kontrola tajných údajů → dotaz na push → připomínka odevzdání odkazu lektorovi přes DM v MS Teams.

## Bonusy v plánu
- `GOAL.md` + `PLAN.md` (tento soubor)
- automatické testy (unit + live scénáře)
- cena a doba každého spuštění v UI

Doplněno po dokončení jádra (výběr uživatele):
- hook typu `http` → audit v UI,
- pokračování konverzace (`resume`),
- strukturovaný výstup u order-agenta (tabulka v UI),
- čtvrté tlačítko „Vyber sám“ (agent `supervisor` se sub-agenty) + porovnání v README.

## Rizika
- `--agent` přes `extra_args`: pokud by vestavěné CLI ignorovalo `tools:`, ukáže to test scénáře 1/2 (seznam nástrojů).
- Spouštění hooků na Windows (shell, `python` vs `python3`): proto `uv run`, ověřit hned v kroku 3.
- Schválení projektového MCP serveru v neinteraktivním režimu: řeší `enabledMcpjsonServers`.
