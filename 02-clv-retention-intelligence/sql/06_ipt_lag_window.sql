-- 06_ipt_lag_window.sql
-- Sumber: 02-clv-retention-intelligence/src/02_cohort_and_ipt.py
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
sequenced AS (
    SELECT
        customer_unique_id,
        order_id,
        purchase_ts,
        order_gmv,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS order_seq,
        LAG(purchase_ts) OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS prev_purchase_ts
    FROM delivered_orders
)
SELECT
    customer_unique_id,
    order_id,
    order_seq,
    purchase_ts,
    prev_purchase_ts,
    order_gmv,
    EXTRACT(EPOCH FROM (purchase_ts - prev_purchase_ts)) / 86400.0 AS ipt_days
FROM sequenced
WHERE order_seq >= 2;
