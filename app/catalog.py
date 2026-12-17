"""Čtení katalogu pro výlohu e-shopu v UI (jen čtení souborů catalog/*.md, žádný model ani agent).

Agenti katalog čtou sami svými nástroji. Tenhle modul jen připraví seznam produktů pro mřížku na stránce.
"""

from __future__ import annotations

import re
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "catalog"

GROUP_ORDER = ["Fotbal", "Volný čas", "Doplňky"]
_FIELD = re.compile(r"^- \*\*(.+?):\*\*\s*(.*)$")
_SIZE = re.compile(r"([^,(]+?)\s*\((?:skladem\s+(\d+)\s*ks|(vyprodáno))\)")
_PRICE = re.compile(r"(\d[\d\s]*)\s*Kč")


def parse_product(text: str, file: str) -> dict | None:
    lines = text.splitlines()
    name = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), None)
    fields = {m.group(1): m.group(2).strip() for ln in lines if (m := _FIELD.match(ln))}
    sku = fields.get("Kód (SKU)")
    price = _PRICE.search(fields.get("Cena", ""))
    if not (name and sku and price):
        return None
    category = fields.get("Kategorie", "")
    group, _, sub = (p.strip() for p in category.partition("–"))
    sizes = [
        {"size": m.group(1).strip(), "stock": 0 if m.group(3) else int(m.group(2))}
        for m in _SIZE.finditer(fields.get("Velikosti a sklad", ""))
    ]
    body = [ln for ln in lines if ln.strip() and not ln.startswith(("#", "- **"))]
    return {
        "sku": sku,
        "name": name,
        "group": group,
        "category": sub or group,
        "price_czk": int(re.sub(r"\s", "", price.group(1))),
        "material": fields.get("Materiál", ""),
        "colors": [c.strip() for c in fields.get("Barvy", "").split(",") if c.strip()],
        "sizes": sizes,
        "stock_total": sum(s["stock"] for s in sizes),
        "detail": fields.get("Detail", ""),
        "description": " ".join(body),
        "file": f"catalog/{file}",
    }


def load_products(folder: Path = CATALOG) -> list[dict]:
    products = []
    for path in sorted(folder.glob("ps-*.md")):
        product = parse_product(path.read_text(encoding="utf-8"), path.name)
        if product:
            products.append(product)
    rank = {g: i for i, g in enumerate(GROUP_ORDER)}
    products.sort(key=lambda p: (rank.get(p["group"], len(rank)), p["category"], p["price_czk"]))
    return products
