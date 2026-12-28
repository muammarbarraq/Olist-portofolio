-- 03_true_repeat_lag.sql
-- Sumber: 02-clv-retention-intelligence/src/01_audit_and_pareto.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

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
