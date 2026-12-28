-- 09_bgnbd_daily_occasions.sql
-- Sumber: 02-clv-retention-intelligence/src/04_clv_and_simulation.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH daily_occasions AS (
    SELECT
        c.customer_unique_id,
        CAST(o.order_purchase_timestamp AS DATE) AS tx_date,
        SUM(oi.price + oi.freight_value) AS occasion_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2
)
SELECT * FROM daily_occasions ORDER BY customer_unique_id, tx_date;
