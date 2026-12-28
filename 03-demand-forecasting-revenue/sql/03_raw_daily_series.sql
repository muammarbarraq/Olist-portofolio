-- 03_raw_daily_series.sql
-- Sumber: 03-demand-forecasting-revenue/src/01_audit_and_timeseries.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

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
