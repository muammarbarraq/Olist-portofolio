-- 02_daily_spine_rolling_windows.sql
-- Sumber: 03-demand-forecasting-revenue/src/01_audit_and_timeseries.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH date_spine AS (
    SELECT CAST(gs AS DATE) AS order_date
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-19', INTERVAL 1 DAY) t(gs)
),
order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(freight_value) AS freight_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
daily_agg AS (
    SELECT
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        COUNT(*) AS orders,
        SUM(og.total_gmv) AS delivered_gmv,
        SUM(og.item_gmv) AS item_gmv,
        SUM(og.freight_gmv) AS freight_gmv,
        SUM(og.items_sold) AS items_sold
    FROM orders o
    JOIN order_gmv og ON o.order_id = og.order_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
    GROUP BY 1
)
SELECT
    ds.order_date,
    DATE_TRUNC('week', ds.order_date) AS week_start,
    EXTRACT(ISODOW FROM ds.order_date) AS iso_dow,
    EXTRACT(DAY FROM ds.order_date) AS dom,
    COALESCE(d.orders, 0) AS orders,
    ROUND(COALESCE(d.delivered_gmv, 0), 2) AS delivered_gmv,
    ROUND(COALESCE(d.item_gmv, 0), 2) AS item_gmv,
    COALESCE(d.items_sold, 0) AS items_sold,
    ROUND(CASE WHEN COALESCE(d.orders, 0) > 0
               THEN COALESCE(d.delivered_gmv, 0) / d.orders ELSE 0 END, 2) AS aov,
    ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma7,
    ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma28,
    ROUND(AVG(COALESCE(d.orders, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS orders_ma7,
    ROUND(AVG(COALESCE(d.orders, 0)) OVER (
        ORDER BY ds.order_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW
    ), 2) AS orders_ma28
FROM date_spine ds
LEFT JOIN daily_agg d ON ds.order_date = d.order_date
ORDER BY ds.order_date;
