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

# 1. Data Audit Query
audit_sql = """
WITH order_agg AS (
    SELECT
        o.order_id,
        o.customer_id,
        o.order_status,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        MIN(oi.shipping_limit_date) AS min_shipping_limit,
        MAX(oi.shipping_limit_date) AS max_shipping_limit,
        COUNT(oi.order_item_id) AS item_count,
        COUNT(DISTINCT oi.seller_id) AS seller_count,
        SUM(oi.price) AS total_price,
        SUM(oi.freight_value) AS total_freight
    FROM orders o
    LEFT JOIN order_items oi ON o.order_id = oi.order_id
    GROUP BY 1,2,3,4,5,6,7,8
)
SELECT
    COUNT(*) AS total_orders,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at IS NULL THEN 1 ELSE 0 END) AS deliv_missing_approved,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_carrier_date IS NULL THEN 1 ELSE 0 END) AS deliv_missing_carrier,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_customer_date IS NULL THEN 1 ELSE 0 END) AS deliv_missing_customer,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at IS NOT NULL AND order_delivered_carrier_date IS NOT NULL
             AND order_delivered_customer_date IS NOT NULL THEN 1 ELSE 0 END) AS deliv_complete_ts,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at < order_purchase_timestamp THEN 1 ELSE 0 END) AS anom_approved_before_purchase,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_carrier_date < order_approved_at THEN 1 ELSE 0 END) AS anom_carrier_before_approved,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_customer_date < order_delivered_carrier_date THEN 1 ELSE 0 END) AS anom_customer_before_carrier,
    SUM(CASE WHEN order_status = 'delivered' AND seller_count > 1 THEN 1 ELSE 0 END) AS deliv_multi_seller,
    SUM(CASE WHEN order_status = 'delivered' AND item_count > 1 THEN 1 ELSE 0 END) AS deliv_multi_item
FROM order_agg
"""
audit_df = con.execute(audit_sql).df()
print("=== DATA AUDIT ===")
print(audit_df.to_string(index=False))

# Check date range & order status distribution
status_df = con.execute("""
SELECT order_status, COUNT(*) AS n,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct
FROM orders GROUP BY 1 ORDER BY n DESC
""").df()
print("\n=== ORDER STATUS ===")
print(status_df.to_string(index=False))

date_range = con.execute("""
SELECT MIN(order_purchase_timestamp) AS min_dt,
       MAX(order_purchase_timestamp) AS max_dt
FROM orders WHERE order_status = 'delivered'
""").df()
print("\n=== DATE RANGE (DELIVERED) ===")
print(date_range.to_string(index=False))

# 2. End-to-End Lead Time Decomposition (SQL CTEs + Window Functions)
# Clean operational dataset:
# - order_status = 'delivered'
# - all 4 timestamps non-null
# - strictly chronological: purchase <= approved <= carrier <= customer
leadtime_sql = """
WITH order_ship AS (
    SELECT
        o.order_id,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        MAX(oi.shipping_limit_date) AS shipping_limit_date,
        SUM(oi.price) AS total_price,
        SUM(oi.freight_value) AS total_freight
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL
      AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
    GROUP BY 1,2,3,4,5,6
),
stages AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) / 86400.0 AS stage1_approval_d,
        EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at)) / 86400.0 AS stage2_seller_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date)) / 86400.0 AS stage3_carrier_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS total_lead_d,
        EXTRACT(EPOCH FROM (order_estimated_delivery_date - order_purchase_timestamp)) / 86400.0 AS promised_lead_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_d,
        CASE WHEN order_delivered_carrier_date > shipping_limit_date THEN 1 ELSE 0 END AS seller_sla_breach,
        GREATEST(0.0, EXTRACT(EPOCH FROM (order_delivered_carrier_date - shipping_limit_date)) / 86400.0) AS seller_breach_excess_d,
        CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
        total_price,
        total_freight
    FROM order_ship
),
summary AS (
    SELECT
        CASE WHEN is_late = 1 THEN 'Terlambat (Late)' ELSE 'Tepat Waktu (On-Time)' END AS delivery_group,
        COUNT(*) AS orders,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
        ROUND(AVG(stage1_approval_d), 2) AS mean_s1_approval,
        ROUND(MEDIAN(stage1_approval_d), 2) AS med_s1_approval,
        ROUND(QUANTILE_CONT(stage1_approval_d, 0.90), 2) AS p90_s1_approval,
        ROUND(AVG(stage2_seller_d), 2) AS mean_s2_seller,
        ROUND(MEDIAN(stage2_seller_d), 2) AS med_s2_seller,
        ROUND(QUANTILE_CONT(stage2_seller_d, 0.90), 2) AS p90_s2_seller,
        ROUND(AVG(stage3_carrier_d), 2) AS mean_s3_carrier,
        ROUND(MEDIAN(stage3_carrier_d), 2) AS med_s3_carrier,
        ROUND(QUANTILE_CONT(stage3_carrier_d, 0.90), 2) AS p90_s3_carrier,
        ROUND(AVG(total_lead_d), 2) AS mean_total_lead,
        ROUND(MEDIAN(total_lead_d), 2) AS med_total_lead,
        ROUND(QUANTILE_CONT(total_lead_d, 0.90), 2) AS p90_total_lead,
        ROUND(AVG(promised_lead_d), 2) AS mean_promised_lead,
        ROUND(AVG(delay_vs_est_d), 2) AS mean_delay_vs_est,
        ROUND(MEDIAN(delay_vs_est_d), 2) AS med_delay_vs_est,
        ROUND(100.0 * AVG(seller_sla_breach), 2) AS seller_breach_rate_pct
    FROM stages
    GROUP BY 1
)
SELECT * FROM summary
"""
leadtime_df = con.execute(leadtime_sql).df()
print("\n=== LEAD TIME DECOMPOSITION (ON-TIME vs LATE) ===")
print(leadtime_df.to_string(index=False))

# Overall stats
overall_sql = """
WITH order_ship AS (
    SELECT
        o.order_id,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        MAX(oi.shipping_limit_date) AS shipping_limit_date
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL
      AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
    GROUP BY 1,2,3,4,5,6
),
stages AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) / 86400.0 AS s1,
        EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at)) / 86400.0 AS s2,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date)) / 86400.0 AS s3,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS tot,
        EXTRACT(EPOCH FROM (order_estimated_delivery_date - order_purchase_timestamp)) / 86400.0 AS prom,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS diff,
        CASE WHEN order_delivered_carrier_date > shipping_limit_date THEN 1 ELSE 0 END AS breach,
        CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END AS late,
        GREATEST(0.0, EXTRACT(EPOCH FROM (order_delivered_carrier_date - shipping_limit_date)) / 86400.0) AS breach_excess
    FROM order_ship
)
SELECT
    COUNT(*) AS n_clean,
    ROUND(AVG(s1), 2) AS mean_s1, ROUND(MEDIAN(s1), 2) AS med_s1, ROUND(QUANTILE_CONT(s1, 0.90), 2) AS p90_s1,
    ROUND(AVG(s2), 2) AS mean_s2, ROUND(MEDIAN(s2), 2) AS med_s2, ROUND(QUANTILE_CONT(s2, 0.90), 2) AS p90_s2,
    ROUND(AVG(s3), 2) AS mean_s3, ROUND(MEDIAN(s3), 2) AS med_s3, ROUND(QUANTILE_CONT(s3, 0.90), 2) AS p90_s3,
    ROUND(AVG(tot), 2) AS mean_tot, ROUND(MEDIAN(tot), 2) AS med_tot, ROUND(QUANTILE_CONT(tot, 0.90), 2) AS p90_tot,
    ROUND(AVG(prom), 2) AS mean_prom, ROUND(MEDIAN(prom), 2) AS med_prom,
    ROUND(AVG(diff), 2) AS mean_diff, ROUND(MEDIAN(diff), 2) AS med_diff,
    ROUND(100.0 * AVG(late), 2) AS late_rate_pct,
    SUM(late) AS late_orders,
    ROUND(100.0 * AVG(breach), 2) AS breach_rate_pct,
    SUM(breach) AS breach_orders,
    ROUND(100.0 * SUM(CASE WHEN breach = 1 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(breach), 0), 2) AS late_rate_given_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 0 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN breach = 0 THEN 1 ELSE 0 END), 0), 2) AS late_rate_given_no_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 1 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(late), 0), 2) AS share_late_with_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 0 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(late), 0), 2) AS share_late_carrier_only,
    -- Of late orders WITH seller breach, how many would have been ON-TIME if seller handed off on shipping_limit_date?
    SUM(CASE WHEN breach = 1 AND late = 1 AND (diff - breach_excess) <= 0 THEN 1 ELSE 0 END) AS late_caused_purely_by_seller,
    SUM(CASE WHEN breach = 1 AND late = 1 AND (diff - breach_excess) > 0 THEN 1 ELSE 0 END) AS late_caused_by_both
FROM stages
"""
overall_df = con.execute(overall_sql).df()
print("\n=== OVERALL CLEAN STATS & ROOT CAUSE ===")
print(overall_df.T.to_string())

# Save to JSON
res = {
    "audit": audit_df.to_dict(orient="records")[0],
    "status": status_df.to_dict(orient="records"),
    "date_range": {k: str(v) for k, v in date_range.to_dict(orient="records")[0].items()},
    "leadtime_by_group": leadtime_df.to_dict(orient="records"),
    "overall": overall_df.to_dict(orient="records")[0],
}
with open(OUT_DIR / "01_leadtime_results.json", "w") as f:
    json.dump(res, f, indent=2, default=str)
print("\nSaved 01_leadtime_results.json")
