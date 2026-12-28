-- 05_cohort_retention_matrix.sql
-- Sumber: 02-clv-retention-intelligence/src/02_cohort_and_ipt.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        DATE_TRUNC('month', CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS order_month,
        SUM(oi.price + oi.freight_value) AS order_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3, 4
),
first_order AS (
    SELECT
        customer_unique_id,
        MIN(order_month) AS cohort_month,
        MIN(purchase_ts) AS first_purchase_ts
    FROM delivered_orders
    GROUP BY customer_unique_id
),
cohort_activity AS (
    SELECT
        f.cohort_month,
        CAST(DATE_DIFF('month', f.cohort_month, d.order_month) AS INTEGER) AS month_offset,
        COUNT(DISTINCT d.customer_unique_id) AS active_customers,
        COUNT(DISTINCT d.order_id) AS orders_in_month,
        SUM(d.order_gmv) AS gmv_in_month
    FROM delivered_orders d
    JOIN first_order f ON d.customer_unique_id = f.customer_unique_id
    WHERE f.cohort_month >= TIMESTAMP '2017-01-01'
      AND f.cohort_month <= TIMESTAMP '2018-08-01'
    GROUP BY 1, 2
),
cohort_sizes AS (
    SELECT
        cohort_month,
        active_customers AS cohort_size,
        gmv_in_month AS m0_gmv
    FROM cohort_activity
    WHERE month_offset = 0
)
SELECT
    STRFTIME(a.cohort_month, '%Y-%m') AS cohort_ym,
    s.cohort_size,
    a.month_offset,
    a.active_customers,
    ROUND(100.0 * a.active_customers / s.cohort_size, 3) AS retention_pct,
    ROUND(a.gmv_in_month, 2) AS gmv_in_month,
    ROUND(a.gmv_in_month / s.cohort_size, 2) AS rev_per_acq_cust,
    ROUND(SUM(a.gmv_in_month) OVER (
        PARTITION BY a.cohort_month ORDER BY a.month_offset
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) / s.cohort_size, 2) AS cum_rev_per_acq_cust
FROM cohort_activity a
JOIN cohort_sizes s ON a.cohort_month = s.cohort_month
WHERE a.month_offset BETWEEN 0 AND 12
ORDER BY a.cohort_month, a.month_offset;
