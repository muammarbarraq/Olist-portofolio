-- 02_frequency_tiers.sql
-- Sumber: 02-clv-retention-intelligence/src/01_audit_and_pareto.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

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
