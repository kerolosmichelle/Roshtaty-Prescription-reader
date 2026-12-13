"""يبني app/data/medicines.db من ملفات data/seed.

الملف اللي بيتولد هو نسخة تطوير صغيرة بنفس الشكل اللي المواصفات بتوصفه
(القسم 7): طبقة مجتمعية rx_medicines، طبقة رسمية rx_eda_products، وview
اسمه v_rx_products بيجمعهم. استبدله بالملف الحقيقي بنفس الأسماء والـ view.

    python scripts/build_db.py [--out app/data/medicines.db]
"""

from __future__ import annotations

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.core.normalize import name_key  # noqa: E402

SEED_DIR = BASE_DIR / "data" / "seed"

SCHEMA = """
CREATE TABLE rx_medicines (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    strength TEXT,
    form_code TEXT,
    form_raw TEXT,
    ingredients TEXT
);

CREATE TABLE rx_eda_products (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    strength TEXT,
    form_code TEXT,
    form_raw TEXT
);

CREATE VIEW v_rx_products AS
    SELECT 'community' AS tier, id, name, name_key, strength, form_code, form_raw, ingredients
    FROM rx_medicines
    UNION ALL
    SELECT 'eda' AS tier, id, name, name_key, strength, form_code, form_raw, NULL AS ingredients
    FROM rx_eda_products;

CREATE TABLE rx_eda_form_map (
    form_raw TEXT PRIMARY KEY,
    form_code TEXT NOT NULL
);

CREATE TABLE rx_ingredients (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL
);

CREATE TABLE rx_product_matches (
    community_id INTEGER,
    eda_id INTEGER,
    score REAL
);

CREATE TABLE rx_data_gaps (
    id INTEGER PRIMARY KEY,
    note TEXT NOT NULL
);

CREATE INDEX idx_rx_medicines_key ON rx_medicines(name_key);
CREATE INDEX idx_rx_eda_key ON rx_eda_products(name_key);
"""


def read_csv(name: str) -> list[dict[str, str]]:
    path = SEED_DIR / name
    if not path.exists():
        raise SystemExit(f"seed file missing: {path}")
    with path.open(encoding="utf-8", newline="") as handle:
        return [row for row in csv.DictReader(handle)]


def build(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()
    connection = sqlite3.connect(out_path)
    try:
        connection.executescript(SCHEMA)

        for row in read_csv("rx_medicines.csv"):
            connection.execute(
                "INSERT INTO rx_medicines (name, name_key, strength, form_code, form_raw, ingredients) "
                "VALUES (?,?,?,?,?,?)",
                (
                    row["name"].strip(),
                    name_key(row["name"]),
                    (row.get("strength") or "").strip(),
                    (row.get("form_code") or "").strip(),
                    (row.get("form_raw") or "").strip(),
                    (row.get("ingredients") or "").strip(),
                ),
            )

        for row in read_csv("rx_eda_products.csv"):
            connection.execute(
                "INSERT INTO rx_eda_products (name, name_key, strength, form_code, form_raw) "
                "VALUES (?,?,?,?,?)",
                (
                    row["name"].strip(),
                    name_key(row["name"]),
                    (row.get("strength") or "").strip(),
                    (row.get("form_code") or "").strip(),
                    (row.get("form_raw") or "").strip(),
                ),
            )

        for row in read_csv("rx_eda_form_map.csv"):
            connection.execute(
                "INSERT OR REPLACE INTO rx_eda_form_map (form_raw, form_code) VALUES (?,?)",
                (row["form_raw"].strip(), row["form_code"].strip()),
            )

        for row in read_csv("rx_ingredients.csv"):
            connection.execute(
                "INSERT INTO rx_ingredients (name, name_key) VALUES (?,?)",
                (row["name"].strip(), name_key(row["name"])),
            )

        by_name = {
            name: pid
            for pid, name in connection.execute("SELECT id, name FROM rx_medicines")
        }
        eda_by_name = {
            name: pid
            for pid, name in connection.execute("SELECT id, name FROM rx_eda_products")
        }
        for row in read_csv("rx_product_matches.csv"):
            community = by_name.get(row["community_name"].strip())
            eda = eda_by_name.get(row["eda_name"].strip())
            if community and eda:
                connection.execute(
                    "INSERT INTO rx_product_matches (community_id, eda_id, score) VALUES (?,?,?)",
                    (community, eda, float(row["score"])),
                )

        for row in read_csv("rx_data_gaps.csv"):
            connection.execute("INSERT INTO rx_data_gaps (note) VALUES (?)", (row["note"].strip(),))

        connection.commit()

        community = connection.execute("SELECT count(*) FROM rx_medicines").fetchone()[0]
        eda = connection.execute("SELECT count(*) FROM rx_eda_products").fetchone()[0]
        total = connection.execute("SELECT count(*) FROM v_rx_products").fetchone()[0]
        print(f"built {out_path}")
        print(f"  rx_medicines     {community}")
        print(f"  rx_eda_products  {eda}")
        print(f"  v_rx_products    {total}")
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(BASE_DIR / "app" / "data" / "medicines.db"))
    args = parser.parse_args()
    build(Path(args.out))
