-- 05_monthly_yoy.sql
-- Sumber: 03-demand-forecasting-revenue/src/01_audit_and_timeseries.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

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
