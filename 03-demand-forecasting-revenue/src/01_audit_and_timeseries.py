import os
import json
import duckdb
import pandas as pd
import numpy as np


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. Full temporal boundary audit (All orders vs Delivered orders)
audit_sql = """
WITH order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(freight_value) AS freight_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
base AS (
    SELECT
        o.order_id,
        o.order_status,
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        COALESCE(og.total_gmv, 0) AS total_gmv,
        COALESCE(og.item_gmv, 0) AS item_gmv,
        COALESCE(og.items_sold, 0) AS items_sold
    FROM orders o
    LEFT JOIN order_gmv og ON o.order_id = og.order_id
)
SELECT
    CASE
        WHEN order_date < DATE '2017-01-09' THEN '1_left_tail_pre_2017_01_09'
        WHEN order_date > DATE '2018-08-19' THEN '3_right_tail_post_2018_08_19'
        ELSE '2_clean_active_window'
    END AS segment,
    COUNT(*) AS all_orders,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS deliv_orders,
    ROUND(SUM(CASE WHEN order_status = 'delivered' THEN total_gmv ELSE 0 END), 2) AS deliv_gmv,
    ROUND(SUM(CASE WHEN order_status = 'delivered' THEN item_gmv ELSE 0 END), 2) AS deliv_item_gmv,
    SUM(CASE WHEN order_status = 'delivered' THEN items_sold ELSE 0 END) AS deliv_items,
    MIN(order_date) AS min_date,
    MAX(order_date) AS max_date
FROM base
GROUP BY 1
ORDER BY 1;
"""
audit_df = con.execute(audit_sql).df()
print("=== TEMPORAL BOUNDARY AUDIT ===")
print(audit_df.to_string(index=False))

# 2. Daily time series over full span (for plotting truncation zones) + clean window with SQL Window Functions
daily_sql = """
WITH date_spine AS (
    SELECT CAST(gs AS DATE) AS order_date
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-19', INTERVAL 1 DAY) t(gs)
),
order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(freight_value) AS freight_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
daily_agg AS (
    SELECT
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        COUNT(*) AS orders,
        SUM(og.total_gmv) AS delivered_gmv,
        SUM(og.item_gmv) AS item_gmv,
        SUM(og.freight_gmv) AS freight_gmv,
        SUM(og.items_sold) AS items_sold
    FROM orders o
    JOIN order_gmv og ON o.order_id = og.order_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
    GROUP BY 1
)
SELECT
    ds.order_date,
    DATE_TRUNC('week', ds.order_date) AS week_start,
    EXTRACT(ISODOW FROM ds.order_date) AS iso_dow,
    EXTRACT(DAY FROM ds.order_date) AS dom,
    COALESCE(d.orders, 0) AS orders,
    ROUND(COALESCE(d.delivered_gmv, 0), 2) AS delivered_gmv,
    ROUND(COALESCE(d.item_gmv, 0), 2) AS item_gmv,
    COALESCE(d.items_sold, 0) AS items_sold,
    ROUND(CASE WHEN COALESCE(d.orders, 0) > 0
               THEN COALESCE(d.delivered_gmv, 0) / d.orders ELSE 0 END, 2) AS aov,
    ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma7,
    ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma28,
    ROUND(AVG(COALESCE(d.orders, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS orders_ma7,
    ROUND(AVG(COALESCE(d.orders, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW
    ), 2) AS orders_ma28
FROM date_spine ds
LEFT JOIN daily_agg d ON ds.order_date = d.order_date
ORDER BY ds.order_date;
"""
daily_df = con.execute(daily_sql).df()
daily_df.to_csv(OUT_DIR / "daily_clean_ts.csv", index=False)

# Also export full raw daily series (2016-09 to 2018-10) for Chart 1 truncation visualization
raw_daily_sql = """
WITH order_gmv AS (
    SELECT order_id, SUM(price + freight_value) AS total_gmv
    FROM order_items GROUP BY 1
)
SELECT
    CAST(o.order_purchase_timestamp AS DATE) AS order_date,
    COUNT(*) AS all_orders,
    SUM(CASE WHEN o.order_status = 'delivered' THEN 1 ELSE 0 END) AS deliv_orders,
    ROUND(SUM(CASE WHEN o.order_status = 'delivered' THEN COALESCE(og.total_gmv, 0) ELSE 0 END), 2) AS deliv_gmv
FROM orders o
LEFT JOIN order_gmv og ON o.order_id = og.order_id
GROUP BY 1
ORDER BY 1;
"""
raw_daily_df = con.execute(raw_daily_sql).df()
raw_daily_df.to_csv(OUT_DIR / "daily_raw_ts.csv", index=False)

# 3. Clean Weekly Time Series (84 complete Mon-Sun weeks) with Window Functions (WoW, MA4, YoY)
weekly_sql = """
WITH order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
weekly_agg AS (
    SELECT
        CAST(DATE_TRUNC('week', CAST(o.order_purchase_timestamp AS DATE)) AS DATE) AS week_start,
        COUNT(*) AS orders,
        ROUND(SUM(og.total_gmv), 2) AS delivered_gmv,
        ROUND(SUM(og.item_gmv), 2) AS item_gmv,
        SUM(og.items_sold) AS items_sold,
        ROUND(SUM(og.total_gmv) / COUNT(*), 2) AS aov
    FROM orders o
    JOIN order_gmv og ON o.order_id = og.order_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
    GROUP BY 1
)
SELECT
    ROW_NUMBER() OVER (ORDER BY week_start) AS week_idx,
    week_start,
    orders,
    delivered_gmv,
    item_gmv,
    items_sold,
    aov,
    ROUND(AVG(delivered_gmv) OVER (
        ORDER BY week_start ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma4,
    ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 1) OVER (ORDER BY week_start))
          / NULLIF(LAG(delivered_gmv, 1) OVER (ORDER BY week_start), 0), 2) AS wow_gmv_pct,
    ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 52) OVER (ORDER BY week_start))
          / NULLIF(LAG(delivered_gmv, 52) OVER (ORDER BY week_start), 0), 2) AS yoy_gmv_pct,
    ROUND(SUM(delivered_gmv) OVER (ORDER BY week_start), 2) AS cum_gmv
FROM weekly_agg
ORDER BY week_start;
"""
weekly_df = con.execute(weekly_sql).df()
weekly_df.to_csv(OUT_DIR / "weekly_clean_ts.csv", index=False)

# 4. Monthly YoY comparison (Jan-Jul 2018 vs Jan-Jul 2017)
monthly_yoy_sql = """
WITH order_gmv AS (
    SELECT order_id, SUM(price + freight_value) AS total_gmv
    FROM order_items GROUP BY 1
),
m AS (
    SELECT
        EXTRACT(YEAR FROM CAST(o.order_purchase_timestamp AS DATE)) AS yr,
        EXTRACT(MONTH FROM CAST(o.order_purchase_timestamp AS DATE)) AS mo,
        COUNT(*) AS orders,
        ROUND(SUM(og.total_gmv), 2) AS gmv
    FROM orders o
    JOIN order_gmv og ON o.order_id = og.order_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-01' AND DATE '2018-07-31'
    GROUP BY 1, 2
)
SELECT
    m18.mo AS month,
    m17.orders AS orders_2017,
    m18.orders AS orders_2018,
    ROUND(100.0 * (m18.orders - m17.orders) / m17.orders, 1) AS yoy_orders_pct,
    m17.gmv AS gmv_2017,
    m18.gmv AS gmv_2018,
    ROUND(100.0 * (m18.gmv - m17.gmv) / m17.gmv, 1) AS yoy_gmv_pct
FROM m m18
JOIN m m17 ON m18.mo = m17.mo AND m18.yr = 2018 AND m17.yr = 2017
ORDER BY 1;
"""
monthly_yoy_df = con.execute(monthly_yoy_sql).df()
monthly_yoy_df.to_csv(OUT_DIR / "monthly_yoy.csv", index=False)

# Check missing days in clean window
zero_days = int((daily_df["orders"] == 0).sum())
print(f"\nClean Daily Rows: {len(daily_df)} days, Zero-order days: {zero_days}")
print(f"Clean Weekly Rows: {len(weekly_df)} complete Mon-Sun weeks")
print(f"Clean Window Delivered Orders: {int(daily_df['orders'].sum()):,}")
print(f"Clean Window Delivered GMV: R$ {daily_df['delivered_gmv'].sum():,.2f}")
print(f"Clean Window Item GMV: R$ {daily_df['item_gmv'].sum():,.2f}")
print(f"Clean Window Mean Daily Orders: {daily_df['orders'].mean():.1f}, Mean Daily GMV: R$ {daily_df['delivered_gmv'].mean():,.2f}")
print(f"Clean Window Mean Weekly Orders: {weekly_df['orders'].mean():.1f}, Mean Weekly GMV: R$ {weekly_df['delivered_gmv'].mean():,.2f}")

print("\n=== MONTHLY YoY (JAN-JUL 2018 vs 2017) ===")
print(monthly_yoy_df.to_string(index=False))

# Check growth plateau: H1 2018 monthly trend (Jan-Jul 2018)
q1_2018 = weekly_df[(weekly_df["week_start"] >= "2018-01-01") & (weekly_df["week_start"] <= "2018-03-31")]["delivered_gmv"].mean()
q2_2018 = weekly_df[(weekly_df["week_start"] >= "2018-04-01") & (weekly_df["week_start"] <= "2018-06-30")]["delivered_gmv"].mean()
q3_2018 = weekly_df[(weekly_df["week_start"] >= "2018-07-01") & (weekly_df["week_start"] <= "2018-08-19")]["delivered_gmv"].mean()
print(f"\nMean Weekly GMV 2018: Q1=R$ {q1_2018:,.2f} | Q2=R$ {q2_2018:,.2f} | Jul-MidAug=R$ {q3_2018:,.2f}")

summary = {
    "audit_segments": audit_df.assign(
        min_date=audit_df["min_date"].astype(str),
        max_date=audit_df["max_date"].astype(str)
    ).to_dict(orient="records"),
    "clean_start": "2017-01-09",
    "clean_end": "2018-08-19",
    "clean_days": int(len(daily_df)),
    "clean_weeks": int(len(weekly_df)),
    "zero_order_days": zero_days,
    "clean_deliv_orders": int(daily_df["orders"].sum()),
    "clean_deliv_gmv": round(float(daily_df["delivered_gmv"].sum()), 2),
    "clean_item_gmv": round(float(daily_df["item_gmv"].sum()), 2),
    "clean_items_sold": int(daily_df["items_sold"].sum()),
    "clean_aov": round(float(daily_df["delivered_gmv"].sum() / daily_df["orders"].sum()), 2),
    "mean_daily_orders": round(float(daily_df["orders"].mean()), 2),
    "mean_daily_gmv": round(float(daily_df["delivered_gmv"].mean()), 2),
    "mean_weekly_orders": round(float(weekly_df["orders"].mean()), 2),
    "mean_weekly_gmv": round(float(weekly_df["delivered_gmv"].mean()), 2),
    "q1_2018_weekly_gmv": round(float(q1_2018), 2),
    "q2_2018_weekly_gmv": round(float(q2_2018), 2),
    "jul_aug_2018_weekly_gmv": round(float(q3_2018), 2),
}
with open(OUT_DIR / "01_audit_summary.json", "w") as f:
    json.dump(summary, f, indent=2)
print("Saved 01_audit_summary.json successfully.")
