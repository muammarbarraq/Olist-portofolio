import json
import os
import duckdb
import pandas as pd


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. Global Audit: customer_id vs customer_unique_id (all orders vs delivered)
q_audit = """
WITH order_gmv AS (
    SELECT
        o.order_id,
        o.customer_id,
        c.customer_unique_id,
        o.order_status,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
        COALESCE(oi.item_gmv, 0) AS item_gmv,
        COALESCE(oi.freight_total, 0) AS freight_total,
        COALESCE(oi.item_gmv + oi.freight_total, 0) AS order_total_gmv,
        COALESCE(p.payment_total, 0) AS payment_total
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    LEFT JOIN (
        SELECT order_id, SUM(price) AS item_gmv, SUM(freight_value) AS freight_total
        FROM order_items GROUP BY order_id
    ) oi ON o.order_id = oi.order_id
    LEFT JOIN (
        SELECT order_id, SUM(payment_value) AS payment_total
        FROM payments GROUP BY order_id
    ) p ON o.order_id = p.order_id
)
SELECT
    COUNT(*) AS total_orders_all,
    COUNT(DISTINCT customer_id) AS distinct_customer_id_all,
    COUNT(DISTINCT customer_unique_id) AS distinct_unique_customers_all,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    COUNT(DISTINCT CASE WHEN order_status = 'delivered' THEN customer_id END) AS delivered_customer_id,
    COUNT(DISTINCT CASE WHEN order_status = 'delivered' THEN customer_unique_id END) AS delivered_unique_customers,
    SUM(CASE WHEN order_status = 'delivered' THEN order_total_gmv ELSE 0 END) AS delivered_total_gmv,
    SUM(CASE WHEN order_status = 'delivered' THEN item_gmv ELSE 0 END) AS delivered_item_gmv,
    MIN(CASE WHEN order_status = 'delivered' THEN purchase_ts END) AS min_delivered_purchase_ts,
    MAX(CASE WHEN order_status = 'delivered' THEN purchase_ts END) AS max_delivered_purchase_ts
FROM order_gmv;
"""
audit_df = con.execute(q_audit).df()
print("=== GLOBAL AUDIT ===")
print(audit_df.T)

# 2. Frequency Distribution & Historical CLV by Frequency Tier (Delivered Orders)
q_freq = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        SUM(oi.price + oi.freight_value) AS order_gmv,
        SUM(oi.price) AS item_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3
),
cust_agg AS (
    SELECT
        customer_unique_id,
        COUNT(DISTINCT order_id) AS order_cnt,
        SUM(order_gmv) AS total_clv,
        AVG(order_gmv) AS avg_aov,
        MIN(purchase_ts) AS first_ts,
        MAX(purchase_ts) AS last_ts,
        EXTRACT(EPOCH FROM (MAX(purchase_ts) - MIN(purchase_ts))) / 86400.0 AS lifespan_days
    FROM delivered_orders
    GROUP BY customer_unique_id
),
tiered AS (
    SELECT
        CASE
            WHEN order_cnt = 1 THEN '1x (One-Time)'
            WHEN order_cnt = 2 THEN '2x (Repeat)'
            WHEN order_cnt = 3 THEN '3x (Loyal)'
            ELSE '4x+ (VIP Repeat)'
        END AS freq_tier,
        CASE
            WHEN order_cnt = 1 THEN 1
            WHEN order_cnt = 2 THEN 2
            WHEN order_cnt = 3 THEN 3
            ELSE 4
        END AS tier_sort,
        *
    FROM cust_agg
)
SELECT
    tier_sort,
    freq_tier,
    COUNT(*) AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 2) AS cust_pct,
    SUM(order_cnt) AS total_orders,
    ROUND(SUM(total_clv), 2) AS total_gmv,
    ROUND(100.0 * SUM(total_clv) / SUM(SUM(total_clv)) OVER(), 2) AS gmv_pct,
    ROUND(AVG(total_clv), 2) AS avg_clv,
    ROUND(MEDIAN(total_clv), 2) AS median_clv,
    ROUND(AVG(avg_aov), 2) AS avg_aov,
    ROUND(AVG(lifespan_days), 1) AS avg_lifespan_days
FROM tiered
GROUP BY tier_sort, freq_tier
ORDER BY tier_sort;
"""
freq_df = con.execute(q_freq).df()
print("\n=== FREQUENCY TIER DISTRIBUTION ===")
print(freq_df.to_string(index=False))
freq_df.to_csv(OUT_DIR / "freq_tiers.csv", index=False)

# 3. True Repeat vs Same-Day Multi-Order Splits
q_true_repeat = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        SUM(oi.price + oi.freight_value) AS order_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3
),
ordered AS (
    SELECT
        customer_unique_id,
        order_id,
        purchase_ts,
        order_gmv,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS rn,
        LAG(purchase_ts) OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS prev_ts
    FROM delivered_orders
),
cust_repeat_flags AS (
    SELECT
        customer_unique_id,
        COUNT(*) AS order_cnt,
        SUM(order_gmv) AS total_clv,
        MAX(CASE WHEN rn > 1 THEN EXTRACT(EPOCH FROM (purchase_ts - prev_ts)) / 3600.0 ELSE NULL END) AS max_gap_hours,
        MAX(CASE WHEN rn > 1 THEN EXTRACT(EPOCH FROM (purchase_ts - prev_ts)) / 86400.0 ELSE NULL END) AS max_gap_days,
        MIN(CASE WHEN rn = 2 THEN EXTRACT(EPOCH FROM (purchase_ts - prev_ts)) / 3600.0 ELSE NULL END) AS gap_1_2_hours
    FROM ordered
    GROUP BY customer_unique_id
)
SELECT
    COUNT(*) AS total_unique_customers,
    SUM(CASE WHEN order_cnt >= 2 THEN 1 ELSE 0 END) AS raw_repeat_customers,
    ROUND(100.0 * SUM(CASE WHEN order_cnt >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS raw_repeat_rate_pct,
    SUM(CASE WHEN order_cnt >= 2 AND max_gap_hours <= 24 THEN 1 ELSE 0 END) AS same_day_only_customers,
    SUM(CASE WHEN order_cnt >= 2 AND max_gap_hours > 24 THEN 1 ELSE 0 END) AS true_repeat_gt24h_customers,
    ROUND(100.0 * SUM(CASE WHEN order_cnt >= 2 AND max_gap_hours > 24 THEN 1 ELSE 0 END) / COUNT(*), 2) AS true_repeat_gt24h_pct,
    SUM(CASE WHEN order_cnt >= 2 AND max_gap_days > 7 THEN 1 ELSE 0 END) AS true_repeat_gt7d_customers,
    ROUND(100.0 * SUM(CASE WHEN order_cnt >= 2 AND max_gap_days > 7 THEN 1 ELSE 0 END) / COUNT(*), 2) AS true_repeat_gt7d_pct,
    ROUND(100.0 * SUM(CASE WHEN order_cnt >= 2 AND max_gap_hours <= 24 THEN 1 ELSE 0 END) /
          NULLIF(SUM(CASE WHEN order_cnt >= 2 THEN 1 ELSE 0 END), 0), 2) AS pct_of_repeats_same_day
FROM cust_repeat_flags;
"""
true_rep_df = con.execute(q_true_repeat).df()
print("\n=== TRUE REPEAT VS SAME-DAY SPLIT ===")
print(true_rep_df.T)
true_rep_df.to_csv(OUT_DIR / "true_repeat_audit.csv", index=False)

# 4. Pareto Concentration Curve (Top 1%, 5%, 10%, 20%, 50%, 100%)
q_pareto = """
WITH cust_gmv AS (
    SELECT
        c.customer_unique_id,
        COUNT(DISTINCT o.order_id) AS order_cnt,
        SUM(oi.price + oi.freight_value) AS total_clv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
),
ranked AS (
    SELECT
        customer_unique_id,
        order_cnt,
        total_clv,
        ROW_NUMBER() OVER (ORDER BY total_clv DESC, customer_unique_id) AS rnk,
        COUNT(*) OVER () AS total_cust,
        SUM(total_clv) OVER (ORDER BY total_clv DESC, customer_unique_id
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cum_gmv,
        SUM(total_clv) OVER () AS grand_gmv,
        NTILE(100) OVER (ORDER BY total_clv DESC, customer_unique_id) AS pct_bucket
    FROM cust_gmv
)
SELECT
    pct_bucket,
    COUNT(*) AS cust_in_bucket,
    MAX(rnk) AS cum_customers,
    ROUND(100.0 * MAX(rnk) / MAX(total_cust), 2) AS cum_cust_pct,
    ROUND(MAX(cum_gmv), 2) AS cum_gmv,
    ROUND(100.0 * MAX(cum_gmv) / MAX(grand_gmv), 2) AS cum_gmv_pct,
    ROUND(MIN(total_clv), 2) AS min_clv_in_bucket,
    ROUND(AVG(total_clv), 2) AS avg_clv_in_bucket
FROM ranked
GROUP BY pct_bucket
ORDER BY pct_bucket;
"""
pareto_df = con.execute(q_pareto).df()
pareto_df.to_csv(OUT_DIR / "pareto_curve.csv", index=False)

key_cuts = pareto_df[pareto_df["pct_bucket"].isin([1, 5, 10, 20, 50, 100])]
print("\n=== PARETO CONCENTRATION KEY CUTS ===")
print(key_cuts[["pct_bucket", "cum_customers", "cum_cust_pct", "cum_gmv", "cum_gmv_pct", "min_clv_in_bucket"]].to_string(index=False))

summary = {
    "audit": audit_df.iloc[0].astype(str).to_dict(),
    "true_repeat": true_rep_df.iloc[0].to_dict(),
    "pareto_cuts": key_cuts[["pct_bucket", "cum_customers", "cum_gmv", "cum_gmv_pct", "min_clv_in_bucket"]].to_dict(orient="records"),
    "freq_tiers": freq_df.to_dict(orient="records"),
}
with open(OUT_DIR / "01_audit_summary.json", "w") as f:
    json.dump(summary, f, indent=2, default=str)
print("\nSaved 01_audit_summary.json")
