-- 04_weekly_rolling_yoy.sql
-- Sumber: 03-demand-forecasting-revenue/src/01_audit_and_timeseries.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
weekly_agg AS (
    SELECT
        CAST(DATE_TRUNC('week', CAST(o.order_purchase_timestamp AS DATE)) AS DATE) AS week_start,
        COUNT(*) AS orders,
        ROUND(SUM(og.total_gmv), 2) AS delivered_gmv,
        ROUND(SUM(og.item_gmv), 2) AS item_gmv,
        SUM(og.items_sold) AS items_sold,
        ROUND(SUM(og.total_gmv) / COUNT(*), 2) AS aov
    FROM orders o
    JOIN order_gmv og ON o.order_id = og.order_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
    GROUP BY 1
)
SELECT
    ROW_NUMBER() OVER (ORDER BY week_start) AS week_idx,
    week_start,
    orders,
    delivered_gmv,
    item_gmv,
    items_sold,
    aov,
    ROUND(AVG(delivered_gmv) OVER (
        ORDER BY week_start ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
    ), 2) AS gmv_ma4,
    ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 1) OVER (ORDER BY week_start))
          / NULLIF(LAG(delivered_gmv, 1) OVER (ORDER BY week_start), 0), 2) AS wow_gmv_pct,
    ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 52) OVER (ORDER BY week_start))
          / NULLIF(LAG(delivered_gmv, 52) OVER (ORDER BY week_start), 0), 2) AS yoy_gmv_pct,
    ROUND(SUM(delivered_gmv) OVER (ORDER BY week_start), 2) AS cum_gmv
FROM weekly_agg
ORDER BY week_start;
