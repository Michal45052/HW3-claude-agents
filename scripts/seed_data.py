"""Vytvoří smyšlená testovací data e-shopu Panenka Sport.

- catalog/<sku>.md  … produktový katalog (čte ho agent product-expert a copywriter)
- data/orders.db    … SQLite s objednávkami (čte ho MCP server orders → agent order-agent)

Všechna data jsou vymyšlená. Jména zákazníků i e-maily (@example.com) neexistují.
Skript je deterministický: každé spuštění vytvoří stejná data.

Použití:
    uv run python scripts/seed_data.py            # katalog + databáze
    uv run python scripts/seed_data.py --db X.db  # databáze jinam (testy)
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_DIR = ROOT / "catalog"
DEFAULT_DB = ROOT / "data" / "orders.db"

# ---------------------------------------------------------------------------
# Katalog
# ---------------------------------------------------------------------------
PRODUCTS: list[dict] = [
    {
        "sku": "PS-DRES-76",
        "name": "Retro dres Dloubáček 76",
        "category": "Fotbal – dresy",
        "price": 1490,
        "material": "100 % bavlněný piké 220 g/m², límeček na dva knoflíky",
        "colors": "bílá s červeným lemem, lahvově zelená",
        "sizes": {"S": 12, "M": 20, "L": 15, "XL": 8, "XXL": 0},
        "use": "zápas i ulice: volnější střih 70. let, nosí se volně přes kalhoty",
        "detail": "vyšité číslo 76 na zádech a lem rukávů v kontrastní barvě",
        "care": "praní na 30 °C, nesušit v sušičce",
        "description": "Dres inspirovaný fotbalem 70. let. Měkký piké dýchá, límeček drží tvar i po praní.",
    },
    {
        "sku": "PS-SOUP-TRIBUNA",
        "name": "Tepláková souprava Tribuna",
        "category": "Fotbal – trénink",
        "price": 2790,
        "material": "recyklovaný polyester tricot (65 %) a bavlna (35 %)",
        "colors": "námořnická modrá s bílými pruhy, vínová s krémovými pruhy",
        "sizes": {"S": 5, "M": 9, "L": 11, "XL": 6, "XXL": 2},
        "use": "trénink, rozcvička, cestování na zápas",
        "detail": "tři všité pruhy na rukávech a nohavicích, kovový zip s kroužkem",
        "care": "praní na 30 °C naruby",
        "description": "Klasická souprava s bundou na zip a rovnými kalhotami s manžetou.",
    },
    {
        "sku": "PS-KOP-KLASIK",
        "name": "Kopačky Klasik FG",
        "category": "Fotbal – obuv",
        "price": 2990,
        "material": "svršek z hovězí usně, lisovaná podrážka TPU",
        "colors": "černá s bílým pruhem",
        "sizes": {"39": 3, "40": 6, "41": 8, "42": 10, "43": 7, "44": 4, "45": 2, "46": 0},
        "use": "přírodní tráva (FG – firm ground)",
        "detail": "prodloužený jazyk přes tkaničky jako u kopaček ze 70. let",
        "care": "otřít vlhkým hadříkem, kůži ošetřit krémem, sušit mimo topení",
        "description": "Kožené kopačky s retro jazykem. Kůže se přizpůsobí noze.",
    },
    {
        "sku": "PS-SAL-HALA",
        "name": "Sálovky Halový mistr",
        "category": "Fotbal – obuv",
        "price": 2190,
        "material": "semišová useň, nebarvící gumová podrážka",
        "colors": "hořčicově žlutá, šedomodrá",
        "sizes": {"39": 4, "40": 5, "41": 9, "42": 9, "43": 6, "44": 3, "45": 1, "46": 1},
        "use": "hala, futsal a díky nízkému profilu i do města",
        "detail": "ručně prošitá špička",
        "care": "semiš čistit kartáčkem, impregnovat sprejem",
        "description": "Nízké sálovky, které se hodí na halový fotbal i do kavárny.",
    },
    {
        "sku": "PS-POLO-STRED",
        "name": "Polokošile Středový kruh",
        "category": "Volný čas – trička a polokošile",
        "price": 1290,
        "material": "mercerovaná bavlna 100 %, jemný lesk",
        "colors": "krémová, tmavě zelená, cihlová",
        "sizes": {"S": 10, "M": 14, "L": 14, "XL": 7, "XXL": 3},
        "use": "do společnosti, do práce i na večeři po zápase",
        "detail": "malý vyšitý kruh na hrudi místo velkého loga",
        "care": "praní na 30 °C, žehlit naruby",
        "description": "Elegantní polokošile s úzkým límečkem. Vypadá upraveně, ale nosí se pohodlně.",
    },
    {
        "sku": "PS-MIK-ROCNIK70",
        "name": "Mikina Ročník 70",
        "category": "Volný čas – mikiny",
        "price": 1890,
        "material": "organická bavlna, počesaná teplákovina 400 g/m²",
        "colors": "šedý melír, lahvově zelená",
        "sizes": {"S": 6, "M": 0, "L": 8, "XL": 5, "XXL": 2},
        "use": "volný čas, město, chladnější večery",
        "detail": "žebrované boky ve stylu 70. let a vyšitý nápis Ročník 70",
        "care": "praní na 30 °C, nesušit v sušičce",
        "description": "Pevná mikina s kulatým výstřihem. Silná látka drží tvar roky.",
    },
    {
        "sku": "PS-SALA-KOTEL",
        "name": "Pletená šála Kotel",
        "category": "Doplňky",
        "price": 690,
        "material": "100 % merino vlna",
        "colors": "červeno-bílá, zeleno-krémová",
        "sizes": {"UNI": 40},
        "use": "tribuna, zimní město",
        "detail": "třásně a žakárový vzor míče",
        "care": "ruční praní ve studené vodě",
        "description": "Hřejivá šála pro fanoušky, která nekouše.",
    },
    {
        "sku": "PS-KSILT-PENALTA",
        "name": "Kšiltovka Penalta",
        "category": "Doplňky",
        "price": 590,
        "material": "voskovaná bavlna (waxed canvas), kožený pásek se sponou",
        "colors": "olivová, tmavě hnědá",
        "sizes": {"UNI": 25},
        "use": "léto, město, venkovní trénink",
        "detail": "nízký šestidílný střih a mosazná spona",
        "care": "neprat v pračce, skvrny otřít vlhkým hadříkem",
        "description": "Kšiltovka z voskované bavlny, která odolá i letní přeháňce.",
    },
    {
        "sku": "PS-BUNDA-ZIMA",
        "name": "Zimní bunda Tribuna Zima",
        "category": "Volný čas – bundy",
        "price": 4490,
        "material": "svrchní vlněný melton (70 % vlna), podšívka s recyklovanou vatou 160 g/m²",
        "colors": "tmavě modrá, velbloudí hnědá",
        "sizes": {"S": 2, "M": 0, "L": 4, "XL": 3, "XXL": 1},
        "use": "zimní zápas na tribuně, město; teplotní komfort do −10 °C",
        "detail": "manžestrový límec a kapsy s klopou na knoflík",
        "care": "pouze chemické čištění",
        "description": "Teplá bunda pro fanoušky ze severní tribuny. Vlněný melton chrání před větrem.",
    },
    # ------------------------------------------------------------------ rozšíření sortimentu
    {
        "sku": "PS-DRES-HOST",
        "name": "Venkovní dres Hostující 76",
        "category": "Fotbal – dresy",
        "price": 1490,
        "material": "100 % bavlněný piké 220 g/m², límeček na dva knoflíky",
        "colors": "královská modrá s bílým lemem",
        "sizes": {"S": 8, "M": 14, "L": 12, "XL": 6, "XXL": 2},
        "use": "venkovní zápasy, fanouškovské akce, léto ve městě",
        "detail": "bílý pruh přes hruď a vyšité číslo 76 na zádech",
        "care": "praní na 30 °C, nesušit v sušičce",
        "description": "Venkovní varianta retro dresu. Stejný střih 70. let, modrá barva pro zápasy venku.",
    },
    {
        "sku": "PS-DRES-BRANKAR",
        "name": "Brankářský dres Jistota",
        "category": "Fotbal – dresy",
        "price": 1690,
        "material": "bavlna (60 %) a polyester (40 %), měkčené polstrování na loktech",
        "colors": "lahvově zelená, černá",
        "sizes": {"S": 3, "M": 6, "L": 5, "XL": 4, "XXL": 1},
        "use": "brankář na zápase i tréninku, dlouhý rukáv",
        "detail": "prošívané lokty a límeček s výstřihem do V",
        "care": "praní na 30 °C naruby",
        "description": "Brankářský dres s dlouhým rukávem a polstrovanými lokty, jak se nosil v 70. letech.",
    },
    {
        "sku": "PS-TREN-KLASIK",
        "name": "Trenýrky Klasik 76",
        "category": "Fotbal – trenýrky a štulpny",
        "price": 590,
        "material": "bavlněný kepr (100 % bavlna), pas s gumou a šňůrkou",
        "colors": "bílá, černá, královská modrá",
        "sizes": {"S": 15, "M": 22, "L": 18, "XL": 9, "XXL": 3},
        "use": "zápas, trénink, léto",
        "detail": "krátká délka a lemování nohavic v kontrastní barvě",
        "care": "praní na 40 °C",
        "description": "Krátké fotbalové trenýrky v délce, jaká se hrála v 70. letech.",
    },
    {
        "sku": "PS-STULP-PRUH",
        "name": "Štulpny Pruh",
        "category": "Fotbal – trenýrky a štulpny",
        "price": 290,
        "material": "bavlna (75 %), polyamid (22 %), elastan (3 %), zesílené chodidlo",
        "colors": "bílá s červeno-modrými pruhy, červená s bílými pruhy",
        "sizes": {"35–38": 20, "39–42": 30, "43–46": 18},
        "use": "zápas a trénink, drží chrániče holení",
        "detail": "tři úzké pruhy pod lemem",
        "care": "praní na 40 °C",
        "description": "Klasické podkolenky s pruhy. Zesílené chodidlo vydrží i tvrdé hřiště.",
    },
    {
        "sku": "PS-CHRAN-OBRANA",
        "name": "Chrániče holení Obrana",
        "category": "Fotbal – výbava",
        "price": 390,
        "material": "skořepina z polypropylenu, pěnová podložka EVA",
        "colors": "černá",
        "sizes": {"S": 10, "M": 16, "L": 9},
        "use": "zápas a trénink, vkládají se pod štulpny",
        "detail": "anatomicky tvarovaná skořepina a prodyšné otvory",
        "care": "otřít vlhkým hadříkem, nechat proschnout",
        "description": "Lehké chrániče holení, které pod štulpnami nejsou vidět.",
    },
    {
        "sku": "PS-RUKAV-ROBINS",
        "name": "Brankářské rukavice Robinsonáda",
        "category": "Fotbal – výbava",
        "price": 1190,
        "material": "dlaň z latexu 4 mm, hřbet z neoprenu, suchý zip na zápěstí",
        "colors": "zelená s bílou",
        "sizes": {"7": 3, "8": 6, "9": 8, "10": 5, "11": 2},
        "use": "zápas i trénink na přírodní a umělé trávě",
        "detail": "široký pásek na zápěstí se suchým zipem",
        "care": "ruční praní ve vlažné vodě, sušit mimo topení",
        "description": "Brankářské rukavice s dobrým úchopem i za mokra.",
    },
    {
        "sku": "PS-MIC-KLASIK32",
        "name": "Míč Klasik 32",
        "category": "Fotbal – míče",
        "price": 990,
        "material": "32 ručně šitých panelů ze syntetické kůže, butylová duše",
        "colors": "bílá s černými pětiúhelníky",
        "sizes": {"5": 25, "4": 12},
        "use": "zápas na přírodní trávě; velikost 4 pro mládež",
        "detail": "klasický vzor z 32 panelů, ručně šitý",
        "care": "otřít vlhkým hadříkem, hustit na 0,8 baru",
        "description": "Zápasový míč s klasickým černobílým vzorem.",
    },
    {
        "sku": "PS-MIC-TRENINK",
        "name": "Míč Trénink",
        "category": "Fotbal – míče",
        "price": 490,
        "material": "strojově šitý povrch z TPU, gumová duše",
        "colors": "bílá s červenou",
        "sizes": {"5": 40, "4": 20, "3": 15},
        "use": "trénink, umělá tráva, škvára; velikost 3 pro děti",
        "detail": "odolný povrch, který vydrží i škváru",
        "care": "otřít vlhkým hadříkem",
        "description": "Odolný tréninkový míč za rozumnou cenu.",
    },
    {
        "sku": "PS-TURF-UMELKA",
        "name": "Turfy Umělka TF",
        "category": "Fotbal – obuv",
        "price": 1990,
        "material": "svršek ze semišové usně, gumová podrážka s nízkými kolíčky",
        "colors": "bílá s červeným pruhem",
        "sizes": {"39": 4, "40": 7, "41": 9, "42": 11, "43": 8, "44": 5, "45": 2, "46": 1},
        "use": "umělá tráva (TF – turf) a tvrdé povrchy",
        "detail": "desítky nízkých kolíčků místo kolíků",
        "care": "semiš čistit kartáčkem, sušit mimo topení",
        "description": "Obuv na umělou trávu, ve které se dá dojít i do města.",
    },
    {
        "sku": "PS-TRIKO-ROZCV",
        "name": "Tréninkové tričko Rozcvička",
        "category": "Fotbal – trénink",
        "price": 690,
        "material": "funkční recyklovaný polyester, rychleschnoucí",
        "colors": "červená, šedý melír, námořnická modrá",
        "sizes": {"S": 12, "M": 18, "L": 16, "XL": 8, "XXL": 4},
        "use": "trénink, běh, posilovna",
        "detail": "síťované panely pod pažemi",
        "care": "praní na 30 °C, bez aviváže",
        "description": "Lehké funkční tričko, které rychle schne.",
    },
    {
        "sku": "PS-SUST-LIJAVEC",
        "name": "Šusťáková bunda Lijavec",
        "category": "Fotbal – trénink",
        "price": 1590,
        "material": "nylon s voděodolnou úpravou, síťovaná podšívka, nezateplená",
        "colors": "námořnická modrá s červeným pruhem, černá",
        "sizes": {"S": 4, "M": 7, "L": 9, "XL": 5, "XXL": 2},
        "use": "trénink v dešti, přechodné období, střídačka",
        "detail": "kapuce schovaná v límci",
        "care": "praní na 30 °C, nežehlit",
        "description": "Lehká šusťáková bunda do deště a větru. Na zimu je potřeba vrstva pod ní.",
    },
    {
        "sku": "PS-TERMO-VRSTVA",
        "name": "Termo vrstva Mráz",
        "category": "Fotbal – trénink",
        "price": 790,
        "material": "merino vlna (50 %) a polyester (50 %)",
        "colors": "černá",
        "sizes": {"S": 6, "M": 10, "L": 10, "XL": 5, "XXL": 2},
        "use": "spodní vrstva na zimní trénink a zápas pod dres",
        "detail": "ploché švy, které nedřou",
        "care": "praní na 30 °C, sušit naplocho",
        "description": "Tenké triko s dlouhým rukávem pod dres, hřeje i když zvlhne.",
    },
    {
        "sku": "PS-TRIKO-LOGO",
        "name": "Tričko Ročník 76",
        "category": "Volný čas – trička a polokošile",
        "price": 590,
        "material": "organická bavlna 180 g/m²",
        "colors": "bílá, krémová, černá",
        "sizes": {"XS": 6, "S": 18, "M": 25, "L": 22, "XL": 12, "XXL": 5},
        "use": "každý den, město, volný čas",
        "detail": "malé vyšité logo míče na hrudi",
        "care": "praní na 30 °C naruby",
        "description": "Základní tričko z organické bavlny s malým vyšitým míčem.",
    },
    {
        "sku": "PS-TEPL-KABINA",
        "name": "Tepláky Kabina",
        "category": "Volný čas – kalhoty",
        "price": 1390,
        "material": "organická bavlna, počesaná teplákovina 350 g/m²",
        "colors": "šedý melír, námořnická modrá",
        "sizes": {"S": 7, "M": 11, "L": 10, "XL": 6, "XXL": 2},
        "use": "doma, cesta na trénink, volný čas",
        "detail": "boční pruh a manžety na kotnících",
        "care": "praní na 30 °C",
        "description": "Pohodlné tepláky s pruhem, které ladí k mikině Ročník 70.",
    },
    {
        "sku": "PS-MIK-ZIP",
        "name": "Mikina na zip Střídačka",
        "category": "Volný čas – mikiny",
        "price": 1790,
        "material": "bavlna (80 %) a recyklovaný polyester (20 %)",
        "colors": "vínová, námořnická modrá",
        "sizes": {"S": 5, "M": 8, "L": 8, "XL": 4, "XXL": 1},
        "use": "trénink, cestování, chladnější večery",
        "detail": "kovový zip a límec ke krku jako u soupravy",
        "care": "praní na 30 °C, zapnout zip",
        "description": "Mikina na zip se stojáčkem, mezi tréninkovou soupravou a městem.",
    },
    {
        "sku": "PS-BUNDA-HARR",
        "name": "Bunda Harrington Trenér",
        "category": "Volný čas – bundy",
        "price": 3290,
        "material": "voskovaná bavlna, kostkovaná bavlněná podšívka",
        "colors": "olivová, námořnická modrá, béžová",
        "sizes": {"S": 3, "M": 5, "L": 6, "XL": 3, "XXL": 0},
        "use": "jaro a podzim, město, do společnosti",
        "detail": "kostkovaná podšívka a límec na patentku",
        "care": "neprat v pračce, skvrny otřít vlhkým hadříkem",
        "description": "Přechodná bunda klasického střihu, jakou nosili trenéři u lajny.",
    },
    {
        "sku": "PS-TASKA-VYJEZD",
        "name": "Taška přes rameno Výjezd",
        "category": "Doplňky",
        "price": 1290,
        "material": "bavlněné plátno 450 g/m², kožené úchyty",
        "colors": "námořnická modrá s červeným pruhem",
        "sizes": {"UNI": 15},
        "use": "trénink, výjezd na zápas, víkend; objem 35 l",
        "detail": "oddělená kapsa na kopačky",
        "care": "ruční praní ve studené vodě",
        "description": "Retro taška na trénink s kapsou na kopačky.",
    },
    {
        "sku": "PS-BATOH-SATNA",
        "name": "Batoh Šatna",
        "category": "Doplňky",
        "price": 1490,
        "material": "recyklovaný polyester s voděodolnou úpravou",
        "colors": "černá, námořnická modrá",
        "sizes": {"UNI": 20},
        "use": "škola, práce, trénink; objem 25 l, kapsa na notebook 15\"",
        "detail": "větraná kapsa na obuv na dně",
        "care": "otřít vlhkým hadříkem",
        "description": "Batoh do města i na trénink s odvětranou kapsou na boty.",
    },
    {
        "sku": "PS-KULICH-ZIMA",
        "name": "Kulich Severní tribuna",
        "category": "Doplňky",
        "price": 490,
        "material": "100 % merino vlna",
        "colors": "červená s bílou bambulí, námořnická modrá",
        "sizes": {"UNI": 30},
        "use": "zimní zápas na tribuně, město",
        "detail": "ohrnovací lem a pletená bambule",
        "care": "ruční praní ve studené vodě",
        "description": "Teplý pletený kulich, který ladí se šálou Kotel.",
    },
    {
        "sku": "PS-POTITKA",
        "name": "Potítka Dloubáček (2 ks)",
        "category": "Doplňky",
        "price": 190,
        "material": "froté bavlna (85 %), elastan (15 %)",
        "colors": "bílá, červená, modrá",
        "sizes": {"UNI": 50},
        "use": "trénink, zápas, tenis s kamarády",
        "detail": "vyšitý míč na každém potítku",
        "care": "praní na 40 °C",
        "description": "Pár froté potítek na zápěstí, jako na fotografiích z 70. let.",
    },
]


def product_markdown(p: dict) -> str:
    sizes = ", ".join(
        f"{size} ({'skladem ' + str(qty) + ' ks' if qty else 'vyprodáno'})"
        for size, qty in p["sizes"].items()
    )
    return f"""# {p['name']}

- **Kód (SKU):** {p['sku']}
- **Kategorie:** {p['category']}
- **Cena:** {p['price']} Kč
- **Materiál:** {p['material']}
- **Barvy:** {p['colors']}
- **Velikosti a sklad:** {sizes}
- **Použití:** {p['use']}
- **Detail:** {p['detail']}
- **Péče:** {p['care']}

{p['description']}
"""


def write_catalog(catalog_dir: Path = CATALOG_DIR) -> list[Path]:
    catalog_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for p in PRODUCTS:
        path = catalog_dir / f"{p['sku'].lower()}.md"
        path.write_text(product_markdown(p), encoding="utf-8", newline="\n")
        paths.append(path)
    index = ["# Katalog Panenka Sport", "", f"{len(PRODUCTS)} produktů. Jeden produkt = jeden soubor `<sku>.md`."]
    categories: dict[str, list[dict]] = {}
    for p in PRODUCTS:
        categories.setdefault(p["category"], []).append(p)
    for category in sorted(categories):
        index += ["", f"## {category}", "", "| SKU | Produkt | Cena | Soubor |", "|:--|:--|--:|:--|"]
        for p in categories[category]:
            index.append(f"| {p['sku']} | {p['name']} | {p['price']} Kč | {p['sku'].lower()}.md |")
    (catalog_dir / "README.md").write_text("\n".join(index) + "\n", encoding="utf-8", newline="\n")
    return paths


# ---------------------------------------------------------------------------
# Objednávky
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE orders (
    order_id      TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    email         TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    status        TEXT NOT NULL,
    carrier       TEXT,
    tracking_no   TEXT,
    note          TEXT
);
CREATE TABLE order_items (
    order_id   TEXT NOT NULL REFERENCES orders(order_id),
    sku        TEXT NOT NULL,
    size       TEXT NOT NULL,
    quantity   INTEGER NOT NULL,
    unit_price INTEGER NOT NULL
);
CREATE INDEX idx_orders_email ON orders(email);
"""

# (order_id, jméno, e-mail, vytvořeno, stav, dopravce, číslo zásilky, poznámka, [(sku, velikost, ks)])
ORDERS: list[tuple] = [
    ("PS-1001", "Jan Testovací", "jan.testovaci@example.com", "2026-11-02", "doručena", "Zásilkovna", "Z1001001", None,
     [("PS-DRES-76", "L", 1), ("PS-SALA-KOTEL", "UNI", 1)]),
    ("PS-1002", "Eva Ukázková", "eva.ukazkova@example.com", "2026-11-20", "odeslána", "PPL", "PPL7700123", None,
     [("PS-BUNDA-ZIMA", "S", 1)]),
    ("PS-1003", "Petr Smyšlený", "petr.smysleny@example.com", "2026-12-01", "zaplacena", None, None,
     "čeká na naskladnění velikosti M", [("PS-MIK-ROCNIK70", "M", 1)]),
    ("PS-1004", "Jan Testovací", "jan.testovaci@example.com", "2026-12-10", "přijata", None, None, None,
     [("PS-KOP-KLASIK", "42", 1), ("PS-SOUP-TRIBUNA", "L", 1)]),
    ("PS-1005", "Klára Vzorová", "klara.vzorova@example.com", "2026-10-15", "zrušena", None, None,
     "zrušeno zákazníkem před odesláním", [("PS-POLO-STRED", "M", 2)]),
    ("PS-1006", "Tomáš Fiktivní", "tomas.fiktivni@example.com", "2026-12-12", "odeslána", "Česká pošta", "DR4455667CZ", None,
     [("PS-SAL-HALA", "43", 1), ("PS-KSILT-PENALTA", "UNI", 1)]),
    ("PS-1007", "Lucie Modelová", "lucie.modelova@example.com", "2026-09-30", "vrácena", "PPL", "PPL7700001",
     "vráceno, peníze odeslány 2026-10-12", [("PS-DRES-76", "XXL", 1)]),
    ("PS-1008", "Eva Ukázková", "eva.ukazkova@example.com", "2026-12-15", "přijata", None, None, None,
     [("PS-SALA-KOTEL", "UNI", 2), ("PS-KSILT-PENALTA", "UNI", 1)]),
    ("PS-1009", "Martin Pokusný", "martin.pokusny@example.com", "2026-12-05", "doručena", "Zásilkovna", "Z1009009", None,
     [("PS-POLO-STRED", "L", 1), ("PS-MIK-ROCNIK70", "L", 1)]),
    ("PS-1010", "Petr Smyšlený", "petr.smysleny@example.com", "2026-12-16", "zaplacena", None, None, None,
     [("PS-SOUP-TRIBUNA", "M", 1)]),
    ("PS-1011", "Hana Náhodná", "hana.nahodna@example.com", "2026-12-08", "odeslána", "Zásilkovna", "Z1011011", None,
     [("PS-RUKAV-ROBINS", "8", 1), ("PS-DRES-BRANKAR", "M", 1), ("PS-STULP-PRUH", "39–42", 2)]),
    ("PS-1012", "Ondřej Vymyšlený", "ondrej.vymysleny@example.com", "2026-12-14", "doručena", "PPL", "PPL7701012", None,
     [("PS-MIC-KLASIK32", "5", 1), ("PS-TRIKO-LOGO", "L", 2), ("PS-KULICH-ZIMA", "UNI", 1)]),
]


def write_orders_db(db_path: Path = DEFAULT_DB) -> Path:
    prices = {p["sku"]: p["price"] for p in PRODUCTS}
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)
        for order_id, name, email, created, status, carrier, tracking, note, items in ORDERS:
            conn.execute(
                "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (order_id, name, email, created, status, carrier, tracking, note),
            )
            conn.executemany(
                "INSERT INTO order_items VALUES (?, ?, ?, ?, ?)",
                [(order_id, sku, size, qty, prices[sku]) for sku, size, qty in items],
            )
    conn.close()
    return db_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="cesta k SQLite databázi")
    parser.add_argument("--skip-catalog", action="store_true", help="nevytvářet catalog/")
    args = parser.parse_args()

    if not args.skip_catalog:
        paths = write_catalog()
        print(f"Katalog: {len(paths)} produktů -> {CATALOG_DIR.relative_to(ROOT)}/")
    db = write_orders_db(args.db)
    print(f"Objednávky: {len(ORDERS)} -> {db}")


if __name__ == "__main__":
    main()
