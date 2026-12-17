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
        "name": "Retro dres Dloubák 76",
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
    index = ["# Katalog Panenka Sport", "", "| SKU | Produkt | Kategorie | Cena | Soubor |", "|:--|:--|:--|--:|:--|"]
    for p in PRODUCTS:
        index.append(f"| {p['sku']} | {p['name']} | {p['category']} | {p['price']} Kč | {p['sku'].lower()}.md |")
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
