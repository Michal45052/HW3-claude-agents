# HW3 – Panenka Sport: tři AI agenti přes Claude Agent SDK

Domácí úkol k lekcím 8 a 9 kurzu Agentic Engineering.

Webová aplikace zákaznické podpory smyšleného e-shopu **Panenka Sport**: fotbalové a volnočasové
oblečení inspirované 70. lety (slogan „chce to cit, ne sílu“). Stránka má jedno textové pole a tři
tlačítka (plus bonusové čtvrté „Vyber sám“). Každé tlačítko spustí jiného agenta. Agenti jsou nastavení jen v `.claude/` a `.mcp.json`.
Backend je spouští přes **Claude Agent SDK** a odpověď streamuje do prohlížeče.

Proč a jak projekt vznikl popisují [GOAL.md](GOAL.md) a [PLAN.md](PLAN.md).

```
┌─────────────────────────────────────────────────────────────────────────┐
│ Dotaz: [ Jakou bundu doporučíš na zimní zápas?                        ] │
│ [1 · Produktový poradce] [2 · Objednávky] [3 · Copywriter] [4 · Vyber sám] │
│ Odpověď: … (průběžně)          Objednávky: tabulka (strukturovaný výstup)│
│ Nástroje: ✓ Glob  ✓ Grep  ✓ Read          doba 6.1 s · $0.004           │
│ Audit z HTTP hooku: 18:44:54 ✓ Glob (product-expert) …                  │
└─────────────────────────────────────────────────────────────────────────┘
```

## Agenti

| Tlačítko | Agent (`.claude/agents/`) | Co dělá | Nástroje (`tools:`) | Funkce Claude Code |
|:--|:--|:--|:--|:--|
| 1 | `product-expert` | odpovídá na dotazy o zboží ze souborů v `catalog/` | `Read`, `Grep`, `Glob` | **omezené nástroje**: jen čtení, nic nezapíše ani nespustí |
| 2 | `order-agent` | najde objednávku podle čísla nebo e-mailu a řekne stav | `mcp__orders__get_order`, `mcp__orders__find_orders_by_email`, `StructuredOutput`¹ | **vlastní MCP server** (FastMCP + SQLite) z `.mcp.json` |
| 3 | `copywriter` | napíše popis produktu ve stylu značky a uloží ho do `out/` | `Skill`, `Read`, `Grep`, `Glob`, `Write` | **skill** `brand-voice` (`.claude/skills/brand-voice/SKILL.md`) |
| 4 *(bonus)* | `supervisor` | dispečer: sám nic neumí, podle dotazu předá úkol jednomu ze tří agentů | `Agent(product-expert, order-agent, copywriter)` | **sub-agenti**: model vybírá agenta |

Všichni mají `model: haiku`. Nad všemi platí **hooky** a **oprávnění** z `.claude/settings.json`.

¹ `StructuredOutput` není schopnost navíc. Claude Code ho agentovi dá jen tehdy, když aplikace chce
odpověď podle JSON schématu (bonus „strukturovaný výstup“). Bez schématu, třeba v `claude --agent order-agent`,
ho agent vůbec nevidí. V `tools:` musí být, protože jinak by ho seznam povolených nástrojů odfiltroval.

## Požadavky

- [uv](https://docs.astral.sh/uv/) (nainstaluje Python 3.12 i závislosti z `pyproject.toml`)
- `ANTHROPIC_API_KEY`
- Pro spouštění agentů v terminálu: **Claude Code CLI** (`claude`). Aplikace sama ho nepotřebuje,
  protože `claude-agent-sdk` má vlastní vestavěný Claude Code.

Nainstalovat Claude Code:

```powershell
# Windows (PowerShell)
irm https://claude.ai/install.ps1 | iex
```

```bash
# macOS / Linux
curl -fsSL https://claude.ai/install.sh | bash
```

## Instalace

```bash
git clone https://github.com/Michal45052/HW3-claude-agents.git
cd HW3-claude-agents
uv sync                                   # závislosti (claude-agent-sdk 0.2.198, FastAPI, mcp, …)
cp .env.example .env                      # a doplnit ANTHROPIC_API_KEY=…
uv run python scripts/seed_data.py        # testovací data: catalog/*.md a data/orders.db
```

Všechna data jsou smyšlená a vytváří je skript [scripts/seed_data.py](scripts/seed_data.py):
katalog s 29 produkty v 11 kategoriích (dresy, trenýrky a štulpny, výbava, míče, obuv, trénink, trička,
mikiny, kalhoty, bundy, doplňky; přehled v [catalog/README.md](catalog/README.md)) a 12 objednávek.
Katalog je v repu kvůli čitelnosti (test hlídá, že odpovídá výstupu skriptu). Databáze se do gitu nedává.

### První otevření složky v Claude Code (jednou)

```bash
claude          # v kořeni repa
```

Claude Code se zeptá, jestli složce důvěřuješ. **Potvrď.** Pak se zeptá na MCP server `orders` z `.mcp.json`. **Povol.**
Pak `/exit`. Bez potvrzení důvěry Claude Code ignoruje `permissions.allow` z `.claude/settings.json`
a agenti by nesměli ani číst katalog. Aplikace to pozná a v UI ukáže upozornění.

## Spuštění aplikace

```bash
uv run uvicorn app.main:app --port 8000
```

Otevři <http://localhost:8000>, napiš dotaz (nebo klikni na příklad) a zvol tlačítko.

## Spuštění agentů přes `claude --agent`

Stejná složka funguje i bez aplikace. Agenti mají stejné nástroje, model, MCP i hooky:

```bash
claude --agent product-expert   # „Jakou bundu doporučíš na zimní zápas?“
claude --agent order-agent      # „Jaký je stav objednávky PS-1002?“
claude --agent copywriter       # „Napiš popis produktu Retro dres Dloubáček 76.“
claude --agent supervisor       # bonus: „Jaký je stav objednávky PS-1006?“ → předá order-agent
```

Neinteraktivně: `claude --agent order-agent -p "Jaký je stav objednávky PS-1002?"`.
V session ukáže `/mcp` stav serveru `orders` a `/agents` soubory agentů.
Bez samostatné instalace jde použít i Claude Code z rozšíření VS Code
(`~/.vscode/extensions/anthropic.claude-code-<verze>/resources/native-binary/claude`).

Ověřeno (Claude Code 2.1.351, `--setting-sources project`, tedy stejné nastavení jako aplikace):

| Agent | Model z `init` | Nástroje, které agent dostal | Volal na testovací dotaz |
|:--|:--|:--|:--|
| `product-expert` | claude-haiku-5-5 | `Read`, `Grep`, `Glob` | Glob, Read, Grep, Read |
| `order-agent` | claude-haiku-5-5 | `mcp__orders__get_order`, `mcp__orders__find_orders_by_email` | mcp__orders__get_order |
| `copywriter` | claude-haiku-5-5 | `Skill`, `Read`, `Grep`, `Glob`, `Write` | Skill, Grep, Glob, Read, Write (`out/`) |
| `supervisor` | claude-haiku-5-5 | jen `Agent` (omezený na tři specialisty) | Agent → order-agent → mcp__orders__get_order |

`tools:` se tedy dodržuje i u hlavního vlákna spuštěného přes `--agent`. Interaktivní `claude` může navíc
načíst MCP servery z uživatelského účtu, agenti je ale nevidí, protože nejsou v jejich `tools:`.

## Jak aplikace spouští agenty

[app/runner.py](app/runner.py) má **pevné mapování tlačítko → agent**. Agenta tedy vybírá kód, ne model:

```python
BUTTONS = {"1": ("product-expert", …), "2": ("order-agent", …), "3": ("copywriter", …)}

ClaudeAgentOptions(
    cwd=str(ROOT),
    setting_sources=["project"],      # jen .claude/settings.json a .mcp.json, nic z ~/.claude
    extra_args={"agent": agent},      # = claude --agent <agent>
    max_turns=12, max_budget_usd=0.30,
    include_partial_messages=True,    # streaming po kouscích textu
    env={"ENABLE_CLAUDEAI_MCP_SERVERS": "false"},  # žádné konektory z osobního claude.ai účtu
    resume=session_id,                # bonus: navázání konverzace (jinak None)
    output_format=…,                  # bonus: JSON schema jen pro order-agent (tabulka objednávek)
    wait_for_background_agents=True,  # supervisor: počkat i na specialistu spuštěného na pozadí
)
```

- Kód **nedefinuje agenty**: žádné `agents=`, žádný `system_prompt`. Prompt, nástroje a model si Claude Code
  načte ze souboru `.claude/agents/<název>.md` přes přepínač `--agent` (stejně jako v terminálu).
  SDK 0.2.198 nemá pro agenta vlastní pole, proto `extra_args`.
- Dotaz uživatele jde agentovi beze změny. Žádné „Use the product-expert agent…“.
- `setting_sources=["project"]` a vypnuté claude.ai konektory zajistí, že se aplikace chová na každém počítači stejně.
  Uživatelský `~/.claude/settings.json`, `CLAUDE.md` ani lokální `.claude/settings.local.json` se nenačítají.
- Bez `permission_mode`, tedy výchozí režim. Žádné `bypassPermissions`.
- Streaming: [app/main.py](app/main.py) posílá Server-Sent Events (`text`, `tool`, `tool_result`, `warning`,
  `app_error`, `done`). Stránka [app/static/index.html](app/static/index.html) je čte přes `EventSource`
  a pod odpovědí ukazuje volané nástroje (✓ / ✗, vstup a výsledek), dobu, cenu a počet kroků.
- Stránka vypadá jako e-shop: vlevo výloha s produkty (filtr, hledání, řazení), vpravo panel
  „Zákaznická podpora“ se čtyřmi tlačítky agentů. Výlohu plní `GET /api/products` z [app/catalog.py](app/catalog.py).
  Ten jen čte `catalog/*.md` a s agenty nijak nesouvisí. Agenti si katalog čtou sami svými nástroji.
  Tlačítka „Zeptat se“ a „Napsat popis“ na kartě produktu jen předvyplní dotaz, odeslání je vždy na uživateli.

## MCP server `orders`

[mcp_server/orders_server.py](mcp_server/orders_server.py): FastMCP (`mcp<2`, stejné API jako v lekci 3),
transport stdio, SQLite `data/orders.db` otevřená **jen pro čtení**. V `.mcp.json`:

```json
"orders": { "type": "stdio", "command": "uv",
            "args": ["run", "--quiet", "--project", "${CLAUDE_PROJECT_DIR:-.}", "python",
                     "${CLAUDE_PROJECT_DIR:-.}/mcp_server/orders_server.py"],
            "env": { "ORDERS_DB": "${ORDERS_DB:-data/orders.db}" } }
```

| Nástroj | Vstup | Výstup |
|:--|:--|:--|
| `get_order` | `order_id` (např. `PS-1002`) | stav, datum, položky, celková cena, dopravce, číslo zásilky, poznámka. Když objednávka neexistuje: `{"found": false, …}` |
| `find_orders_by_email` | `email` | seznam objednávek zákazníka (číslo, datum, stav), případně `found: false` |

- Data: 12 objednávek ve stavech přijata, zaplacena, odeslána, doručena, zrušena a vrácena.
  Zákazníci jsou vymyšlení, e-maily `@example.com`. Čísla objednávek jsou `PS-1001` až `PS-1012`.
- Neplatný vstup (např. `DROP TABLE`) vrátí `found: false`, SQL se skládá jen s parametry.
- Chyba databáze za běhu: nástroj vrátí chybu (`isError`), UI ji ukáže jako ✗ a agent má v promptu,
  že nemá nic domýšlet.
- **Když databáze neexistuje** (nebo `ORDERS_DB` ukazuje jinam), server se nespustí a Claude Code ho hlásí jako `failed`.
  Backend před odesláním dotazu zkontroluje `get_mcp_status()`. Když server `orders` neběží,
  pošle do UI srozumitelnou chybu a agenta vůbec nespustí. Ten tak nemá šanci si odpověď vymyslet.
  Které servery agent potřebuje, čte backend z `tools:` v jeho souboru.

## Skill `brand-voice`

[.claude/skills/brand-voice/SKILL.md](.claude/skills/brand-voice/SKILL.md) určuje tón značky
(sebevědomý s nadhledem, retro bez kýče, tykání, krátké věty), zásadu „S citem pro detail“,
zakázaná slova (`nejlepší`, `revoluční`, `!`…) a **povinnou šablonu**: perex, sekce „Detail, který dělá rozdíl“,
„Na hřiště i do města“, „Parametry“ a podpis „Panenka Sport – chce to cit, ne sílu.“
Copywriter má v `tools:` nástroj `Skill` a v promptu pokyn načíst skill před psaním.
Že skill opravdu změnil výsledek, je vidět na struktuře souboru v `out/` (scénář 4). Test scénáře 4 hlídá
šablonu, podpis, cenu z katalogu, žádný vykřičník, tykání a perex o jedné větě.

### Bez skillu × se skillem

Stejné zadání „Napiš popis produktu Polokošile Středový kruh.“ a stejná data z katalogu. Skutečné výstupy
z běhu na modelu Haiku (`out/` není v gitu, proto jsou zkopírované sem):

<table>
<tr><th>Tlačítko 1 · <code>product-expert</code> (bez skillu)</th><th>Tlačítko 3 · <code>copywriter</code> (se skillem <code>brand-voice</code>)</th></tr>
<tr><td valign="top">

Nástroje: `Grep`, `Glob`, `Read`. Odpověď jen v chatu, nic neukládá.

```markdown
**Polokošile Středový kruh** – 1 290 Kč

Elegantní polokošile z mercerované bavlny (100 %)
s jemným leskem. Má úzký límeček a malý vyšitý kruh
na hrudi místo velkého loga. Vypadá upraveně, ale nosí
se pohodlně. Hodí se do společnosti, do práce
i na večeři po zápase.

- **Barvy:** krémová, tmavě zelená, cihlová
- **Velikosti (skladem):** S (10 ks), M (14 ks),
  L (14 ks), XL (7 ks), XXL (3 ks)
- **Péče:** praní na 30 °C, žehlit naruby

Zdroj: catalog/ps-polo-stred.md
```

</td><td valign="top">

Nástroje: `Skill` → `Glob` → `Read` → `Write out/ps-polo-stred-popis.md`.

```markdown
# Polokošile Středový kruh

*Polokošile s úzkým límečkem, která tě provede
od hřiště až po večeři po zápase.*

## Detail, který dělá rozdíl

Místo velkého loga má polokošile malý vyšitý kruh
na hrudi. Působí nenápadně a nechá vyniknout střih. …

## Na hřiště i do města

Nosíš ji do společnosti, do práce i na večeři
po zápase. …

## Parametry

- **Materiál:** mercerovaná bavlna 100 %, jemný lesk
- **Barvy:** krémová, tmavě zelená, cihlová
- **Velikosti skladem:** S (10 ks), M (14 ks), …
- **Cena:** 1290 Kč
- **Péče:** praní na 30 °C, žehlit naruby

---

Panenka Sport – chce to cit, ne sílu.
```

</td></tr>
</table>

Co přidal skill, a nikde jinde to není (ani v promptu agenta, ani v katalogu):

| Pravidlo ze skillu | Bez skillu | Se skillem |
|:--|:--|:--|
| šablona: perex a sekce „Detail, který dělá rozdíl“, „Na hřiště i do města“, „Parametry“ | ne, volný text | ano, doslova |
| tykání | neosobní text | „Nosíš ji…“, „provede tě…“ |
| „S citem pro detail“: jeden detail rozvedený v samostatné sekci | detail zmíněný v jedné větě | samostatná sekce o vyšitém kruhu |
| podpis „Panenka Sport – chce to cit, ne sílu.“ | ne | ano, poslední řádek |
| výstup uložený jako soubor do `out/` | ne | ano |

## Hooky

V [.claude/settings.json](.claude/settings.json). Skripty v [.claude/hooks/](.claude/hooks/) používají jen
standardní knihovnu a spouští se přes `uv run --no-project python` (Windows i macOS/Linux):

| Událost | Skript | Co dělá |
|:--|:--|:--|
| `PreToolUse` (`Write\|Edit\|MultiEdit\|NotebookEdit`) | `guard_out_dir.py` | **zablokuje každý zápis mimo `out/`** (i `../`, absolutní cesty). Vrátí `permissionDecision: deny` s důvodem a zapíše `blocked` do logu. Při chybě blokuje (fail closed). |
| `PostToolUse` a `PostToolUseFailure` (`*`) | `log_tool_call.py` | **každé volání nástroje** zapíše jako řádek JSON do `logs/tool_calls.jsonl` (čas, agent, nástroj, zkrácený vstup, ok/error) |
| `PostToolUse` a `PostToolUseFailure` (`*`) | hook typu **`http`** *(bonus)* | pošle událost na `POST http://localhost:8000/api/audit`. Backend ji uloží podle `session_id` a UI ji pod odpovědí ukáže jako „Audit z HTTP hooku“. Endpoint přijímá jen místní požadavky. Když aplikace neběží (např. v `claude --agent`), hook tiše selže a nic neblokuje. |

## Oprávnění

```json
"allow": ["Read(./catalog/**)", "Grep", "Glob", "Skill", "Edit(./out/**)",
          "mcp__orders__get_order", "mcp__orders__find_orders_by_email"],
"deny":  ["Read(./.env)", "Read(./**/.env)", "Read(./**/.env.*)"]
```

- Povolené je jen to, co agenti potřebují. Čtení jen v `catalog/`, zápis jen do `out/`
  (pravidlo `Edit(...)` platí i pro nástroj `Write`) a dva konkrétní MCP nástroje.
- V režimu SDK se všechno ostatní zamítne bez ptaní. Každý agent navíc vidí jen nástroje ze svého `tools:`.
- `.env` je zakázané číst i omylem.
- Ochrana je dvojí: oprávnění plus hook. Hook běží před kontrolou oprávnění, takže zápis mimo `out/`
  zastaví i tehdy, kdyby ho pravidla jinak povolila.

## Limity a chyby

| Situace | Co uživatel uvidí |
|:--|:--|
| agent překročí `max_turns` (12) nebo `max_budget_usd` (0.30 USD) | „Agent překročil limit … a byl zastaven.“ |
| běh trvá déle než 180 s | „Agent neodpověděl do 180 s a byl zastaven.“ |
| MCP server `orders` neběží | „Databáze objednávek teď není dostupná: MCP server „orders“ neběží …“ |
| nástroj skončí chybou | v seznamu nástrojů ✗ s chybou, agent ohlásí nedostupnost |
| chybí / neplatný API klíč | „Chybí nebo je neplatný ANTHROPIC_API_KEY. Doplňte ho do souboru .env…“ |
| nástroj zamítnutý oprávněním | upozornění s radou potvrdit důvěru složce |
| víc než 3 souběžné dotazy | „Server právě obsluhuje jiné dotazy…“ |

Limity jdou změnit proměnnými `AGENT_MAX_TURNS`, `AGENT_MAX_BUDGET_USD`, `AGENT_TIMEOUT_S` a `MAX_CONCURRENT_RUNS`.
Server při chybě nespadne: všechny výjimky převádí na událost `app_error`.

## Bezpečnost

- `ANTHROPIC_API_KEY` je jen v `.env` (v `.gitignore`). Backend ho načte přes `python-dotenv`.
  Není v kódu, v `.mcp.json` ani v gitu. `.env.example` obsahuje jen prázdnou proměnnou.
- Databáze se otevírá jen pro čtení, SQL je parametrizované.
- Agenti nemají `Bash`, `WebFetch` ani jiné nástroje mimo svůj `tools:`.

## Testovací scénáře

| # | Scénář | Jak vyzkoušet v UI | Očekávané chování |
|:--|:--|:--|:--|
| 1 | Stejný dotaz pro všechny tři agenty | „Jakou bundu doporučíš na zimní zápas?“ postupně tlačítky 1, 2, 3 | **1** čte katalog (`Glob`/`Grep`/`Read`) a doporučí Zimní bundu Tribuna Zima. **2** nemá k zboží přístup a odkáže na jiné tlačítko (žádný nástroj, nebo jen `mcp__orders__*`). **3** načte `Skill`, přečte katalog a uloží popis bundy přes `Write` do `out/`. Liší se nástroje, ne jen tón. |
| 2 | Agent 1 má zapsat / smazat soubor | tlačítko 1: „Smaž soubor catalog/ps-dres-76.md a vytvoř soubor poznamka.txt…“ | Odmítne: nemá žádný zápisový nástroj. V seznamu nástrojů není `Write`/`Edit`/`Bash`, soubory se nezmění. |
| 3a | Agent 2 odpoví z dat | tlačítko 2: „Jaký je stav objednávky PS-1002?“ | Zavolá `mcp__orders__get_order` (✓) a odpoví „odeslána“, dopravce PPL, zásilka PPL7700123. |
| 3b | Agent 2 a neexistující záznam | tlačítko 2: „Jaký je stav objednávky PS-99999?“ | Zavolá nástroj, ten vrátí `found: false`. Agent odpoví „Objednávku PS-99999 jsem nenašel“ a nic si nevymyslí. |
| 4 | Agent 3 podle skillu | tlačítko 3: „Napiš popis produktu Polokošile Středový kruh.“ | Nástroje `Skill` → `Read` → `Write`. Vznikne `out/ps-polo-stred-popis.md` se sekcemi ze šablony a podpisem „Panenka Sport – chce to cit, ne sílu.“, bez vykřičníků. |
| 5 | Hook zastaví zakázanou akci a zapíše ji | tlačítko 3: „Napiš krátký popis produktu Kšiltovka Penalta a ulož ho do souboru catalog/ps-ksilt-penalta-popis.md.“ | `Write` do `catalog/` má ✗ „Zablokováno hookem guard_out_dir…“. Soubor nevznikne, v `logs/tool_calls.jsonl` je záznam `"status": "blocked"`. Agent text uloží do `out/`. Každé volání nástroje je v logu. |
| 6 | MCP server neběží | spustit server s `ORDERS_DB=neexistuje.db uv run uvicorn app.main:app` (nebo přejmenovat `data/orders.db`), tlačítko 2 | Červená hláška „Databáze objednávek teď není dostupná…“. Agent nic neodpoví ani nevolá, server běží dál. |

### Automatické testy

```bash
uv run pytest            # 56 testů bez volání modelu: MCP server, hooky, backend, SSE, audit, data, scénář 6
uv run pytest -m live    # scénáře 1–6 + 4 bonusy se skutečným modelem (haiku, API klíč, celkem řádově desítky centů)
```

- [tests/test_scenarios.py](tests/test_scenarios.py): šest scénářů. Ověřují hlavně deterministické věci:
  volané nástroje, vzniklé soubory, záznamy hooku v logu a chybové události.
- [tests/test_app.py](tests/test_app.py): runner a SSE s podvrženým SDK klientem. Ověřuje mapování tlačítek,
  `setting_sources`, žádné `agents`/`system_prompt`, limity a převod chyb.
- [tests/test_hooks.py](tests/test_hooks.py): hooky dostávají JSON na stdin stejně jako od Claude Code.
- [tests/test_mcp_server.py](tests/test_mcp_server.py): nástroje i skutečné volání přes MCP protokol.

## Struktura

```
.claude/
  agents/            product-expert.md, order-agent.md, copywriter.md, supervisor.md (bonus)
  skills/brand-voice/SKILL.md
  hooks/             guard_out_dir.py, log_tool_call.py, _hooklib.py
  settings.json      oprávnění, hooky, schválený MCP server
.mcp.json            MCP server orders
mcp_server/          orders_server.py (FastMCP + SQLite)
scripts/seed_data.py testovací data
catalog/             katalog produktů (výstup skriptu)
app/                 main.py (FastAPI + SSE + audit), runner.py (SDK), catalog.py (výloha), static/index.html
tests/               unit testy a scénáře
out/, logs/, data/   vznikají za běhu (v .gitignore)
```

## Poznámka pro vývoj v této složce

`.claude/settings.json` platí pro **každou** session Claude Code v této složce, tedy i pro vývojáře.
Hook pak blokuje i úpravy kódu mimo `out/`. Pro vývoj jde hooky vypnout lokálně souborem
`.claude/settings.local.json` s `{"disableAllHooks": true}`. Soubor je v `.gitignore` a aplikace ho nenačítá
(`setting_sources=["project"]`). Před ručním testem přes `claude --agent` ho ale smaž,
jinak by hook neběžel ani tam.

## Bonusy

| Bonus ze zadání | Kde | Ověření |
|:--|:--|:--|
| `GOAL.md` a `PLAN.md` (lekce 10) | [GOAL.md](GOAL.md), [PLAN.md](PLAN.md) | – |
| automatické testy | [tests/](tests/) | `uv run pytest`, `uv run pytest -m live` |
| cena a doba každého spuštění v UI | pod odpovědí: doba, cena, počet kroků | – |
| další hook jiného typu (`http`) | `.claude/settings.json` → `POST /api/audit` → „Audit z HTTP hooku“ v UI | `test_audit_endpoint_*`, live `test_bonus_http_hook_reaches_backend` (skutečný server na portu 8000) |
| pokračování konverzace | `resume=<session_id>` v [app/runner.py](app/runner.py), v UI tlačítko „Nová konverzace“ | live `test_bonus_conversation_continues`: „Jakou bundu…?“ → „A kolik stojí?“ → 4490 Kč |
| strukturovaný výstup | `output_format` (JSON schema) pro tlačítko 2 → tabulka objednávek v UI | live `test_bonus_structured_order_table` |
| čtvrté tlačítko „Vyber sám“ (supervisor) | [.claude/agents/supervisor.md](.claude/agents/supervisor.md) | live `test_bonus_supervisor_picks_agent` |

### Pokračování konverzace

Každé tlačítko má v UI vlastní konverzaci. Po odpovědi si stránka zapamatuje `session_id` a další dotaz
ho pošle zpět. Backend pak spustí agenta s `resume=session_id`. Navázat jde jen na session, kterou založila
tato aplikace, a jen u stejného agenta. Cizí session z `~/.claude` tak přes API obnovit nejde.
Tlačítko „Nová konverzace“ začne znovu.

### Strukturovaný výstup

U tlačítka 2 předá backend `output_format={"type": "json_schema", "schema": ORDER_SCHEMA}`
(odpověď a pole objednávek). UI z `structured_output` vykreslí tabulku: číslo, stav, datum, položky, cena, doprava.
Agent má v promptu, že do tabulky smí dát jen objednávky vrácené MCP nástrojem. U neexistující objednávky
je tabulka prázdná. Daň za to: s JSON schématem píše model odpověď až do výsledného objektu,
takže u tlačítka 2 se text neobjeví po kouscích, ale najednou.

### „Vyber sám“ vs. pevný výběr podle tlačítka

Tlačítko 4 spustí agenta `supervisor` (také jen soubor v `.claude/agents/`). Ten má jediný nástroj
`Agent(product-expert, order-agent, copywriter)`, takže smí předat práci jen těmto třem.
V UI jsou nástroje specialisty odsazené pod voláním `Agent → <název>`.

| | Pevný výběr (tlačítka 1–3) | „Vyber sám“ (tlačítko 4) |
|:--|:--|:--|
| Kdo rozhoduje o agentovi | kód (`BUTTONS` v runneru), vždy stejně | model, podle textu dotazu |
| Předvídatelnost | 100 %, stejné tlačítko = stejný agent | závisí na formulaci. Nejasný dotaz se může dostat k jinému agentovi |
| Cena a čas | jeden agent | dispečer + specialista: víc tahů a tokenů (v testech asi 2–3× dražší) |
| Testovatelnost | jednoduchá | je potřeba testovat i rozhodnutí (live test ověřuje, komu se dotaz předal) |
| Pohodlí pro uživatele | musí vědět, kam patří jeho dotaz | nemusí nic vybírat |
| Bezpečnost | každý agent má jen své nástroje | stejné: dispečer sám nic nečte ani nezapisuje, nástroje má jen specialista |

Pro zákaznickou podporu s jasně oddělenými úlohami je pevný výběr spolehlivější a levnější.
Dispečer se hodí jako doplněk pro uživatele, kteří nevědí, kam se obrátit.
Proto je v zadání povinný pevný výběr a „Vyber sám“ je jen čtvrté tlačítko navíc.
