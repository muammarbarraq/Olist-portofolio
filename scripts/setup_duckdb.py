#!/usr/bin/env python3
"""Unduh 9 CSV autentik Olist dan bangun data/olist_clean.duckdb.

Jalankan dari root repositori:
    python scripts/setup_duckdb.py
"""
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = REPO_ROOT / "data" / "raw"
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"

# Mirror resmi Olist di GitHub (dataset publik Brazilian E-Commerce).
BASE_URL = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets"

CSV_FILES = [
    "olist_customers_dataset.csv",
    "olist_geolocation_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]


def download_csvs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name in CSV_FILES:
        dest = RAW_DIR / name
        if dest.exists() and dest.stat().st_size > 0:
            print(f"[skip] {name} sudah ada ({dest.stat().st_size:,} bytes)")
            continue
        url = f"{BASE_URL}/{name}"
        print(f"[unduh] {url}")
        urllib.request.urlretrieve(url, dest)
        print(f"        tersimpan {dest} ({dest.stat().st_size:,} bytes)")


def build_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    con = duckdb.connect(str(DB_PATH))
    raw = RAW_DIR.as_posix()

    con.execute(
        f"CREATE TABLE customers AS SELECT * FROM read_csv_auto('{raw}/olist_customers_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE sellers AS SELECT * FROM read_csv_auto('{raw}/olist_sellers_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE orders AS SELECT * FROM read_csv_auto('{raw}/olist_orders_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE order_items AS SELECT * FROM read_csv_auto('{raw}/olist_order_items_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE payments AS SELECT * FROM read_csv_auto('{raw}/olist_order_payments_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE geolocation AS SELECT * FROM read_csv_auto('{raw}/olist_geolocation_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE products_raw AS SELECT * FROM read_csv_auto('{raw}/olist_products_dataset.csv')"
    )
    con.execute(
        f"CREATE TABLE category_translation AS SELECT * FROM read_csv_auto('{raw}/product_category_name_translation.csv')"
    )
    con.execute(
        f"CREATE TABLE reviews_raw AS SELECT * FROM read_csv_auto('{raw}/olist_order_reviews_dataset.csv')"
    )

    # Satu review per order: ambil jawaban terbaru agar skor tetap bilangan bulat 1-5.
    # Strategi ini mereproduksi n_obs = 94.443 pada pemodelan kausal Proyek 1.
    con.execute(
        """
        CREATE TABLE reviews AS
        SELECT * EXCLUDE (rn)
        FROM (
            SELECT
                *,
                ROW_NUMBER() OVER (
                    PARTITION BY order_id
                    ORDER BY review_answer_timestamp DESC, review_creation_date DESC, review_id DESC
                ) AS rn
            FROM reviews_raw
        )
        WHERE rn = 1
        """
    )

    con.execute(
        """
        CREATE TABLE products AS
        SELECT
            p.*,
            COALESCE(t.product_category_name_english, p.product_category_name, 'unknown') AS category_en
        FROM products_raw p
        LEFT JOIN category_translation t
            ON p.product_category_name = t.product_category_name
        """
    )

    # Median lat/lng per prefix CEP agar jarak Haversine stabil terhadap outlier geolokasi.
    con.execute(
        """
        CREATE TABLE geo_agg AS
        SELECT
            geolocation_zip_code_prefix,
            MEDIAN(geolocation_lat) AS lat,
            MEDIAN(geolocation_lng) AS lng
        FROM geolocation
        GROUP BY 1
        """
    )

    counts = con.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM orders) AS orders,
            (SELECT COUNT(*) FROM customers) AS customers,
            (SELECT COUNT(*) FROM order_items) AS order_items,
            (SELECT COUNT(*) FROM reviews) AS reviews,
            (SELECT COUNT(*) FROM products) AS products,
            (SELECT COUNT(*) FROM sellers) AS sellers,
            (SELECT COUNT(*) FROM payments) AS payments,
            (SELECT COUNT(*) FROM geo_agg) AS geo_agg
        """
    ).df()
    print("\n=== olist_clean.duckdb siap ===")
    print(counts.to_string(index=False))
    print(f"Lokasi: {DB_PATH}")
    con.close()


def main() -> int:
    download_csvs()
    missing = [name for name in CSV_FILES if not (RAW_DIR / name).exists()]
    if missing:
        print("CSV belum lengkap:", ", ".join(missing), file=sys.stderr)
        return 1
    build_database()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
