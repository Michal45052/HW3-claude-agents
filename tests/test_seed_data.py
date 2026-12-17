"""Skript s testovacími daty je deterministický a katalog v repu odpovídá jeho výstupu."""

import sqlite3

import seed_data
from conftest import ROOT


def test_committed_catalog_matches_script(tmp_path):
    seed_data.write_catalog(tmp_path)
    generated = {p.name: p.read_text(encoding="utf-8") for p in tmp_path.iterdir()}
    committed = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "catalog").iterdir()}
    assert generated == committed


def test_orders_db(tmp_path):
    db = seed_data.write_orders_db(tmp_path / "o.db")
    with sqlite3.connect(db) as conn:
        assert conn.execute("SELECT count(*) FROM orders").fetchone()[0] == len(seed_data.ORDERS)
        emails = [r[0] for r in conn.execute("SELECT email FROM orders")]
    conn.close()
    assert all(e.endswith("@example.com") for e in emails)
