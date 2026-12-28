-- 04_pareto_clv.sql
-- Sumber: 02-clv-retention-intelligence/src/01_audit_and_pareto.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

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
