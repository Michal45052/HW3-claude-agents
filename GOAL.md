# GOAL – co stavíme a proč

## Co

Webová aplikace zákaznické podpory pro smyšlený e-shop **Panenka Sport**: fotbalové a volnočasové
oblečení inspirované 70. lety, z kvalitních materiálů. Hezké a nadčasové, na hřiště i do společnosti.
Slogan: **„Panenka Sport – chce to cit, ne sílu.“**

Stránka má jedno textové pole a tři tlačítka. Každé tlačítko spustí jiného AI agenta:

| Tlačítko | Agent | Umí | Funkce Claude Code |
|:--|:--|:--|:--|
| 1 | `product-expert` | odpovídá na dotazy o zboží ze souborů v `catalog/` | omezené nástroje: jen `Read`, `Grep`, `Glob` |
| 2 | `order-agent` | najde objednávku a řekne její stav | vlastní MCP server (FastMCP + SQLite) z `.mcp.json` |
| 3 | `copywriter` | napíše popis produktu ve stylu značky a uloží ho do `out/` | skill `brand-voice` |

Hook v `.claude/settings.json` zablokuje každý zápis mimo `out/` a zapíše každé volání nástroje do `logs/`.

## Proč

Úkol spojuje lekci 8 (nastavení agentů v `.claude/`) a lekci 9 (spouštění z kódu přes Claude Agent SDK).
Cílem je ukázat, že:

1. **Agenti se liší schopnostmi, ne tónem.** Každý má jiné nástroje: čtení souborů, MCP nad databází, skill a zápis.
2. **Konfigurace žije v projektu, ne v kódu.** Agenti, skill, hook, oprávnění a MCP jsou jen v `.claude/` a `.mcp.json`.
   Kód je nedefinuje (žádné `agents=` ani `system_prompt`), jen vybere agenta podle tlačítka.
3. **Stejné chování všude.** Aplikace načítá jen nastavení projektu (`setting_sources=["project"]`),
   takže se chová stejně na každém počítači. Stejná složka funguje i v `claude --agent <název>`.
4. **Bezpečně a s limity.** Minimální oprávnění, žádné `bypassPermissions`, limit tahů a ceny,
   API klíč jen v `.env`. Chyba MCP serveru nebo nástroje se v UI ukáže jako srozumitelná zpráva,
   aplikace nespadne a agent si nic nevymyslí.

## Hotovo, když

- Všech 12 bodů povinného jádra ze zadání je splněno.
- Všech 6 testovacích scénářů je popsaných v README a ověřených (automaticky, kde to jde).
- README podle sekce „Forma odevzdání“: spuštění aplikace i agentů přes `claude --agent`,
  tabulka agentů, popis MCP serveru, scénáře a očekávané chování.
- Repo neobsahuje tajné údaje ani osobní soubory. Všechna data jsou smyšlená a vytváří je skript.

## Mimo rozsah

- Přihlašování uživatelů, skutečný e-shop, platby.
- Frontend framework (stačí jedna HTML stránka).
- Nasazení na server (aplikace běží lokálně).
