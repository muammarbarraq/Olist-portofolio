-- 06_abc_xyz_categories.sql
-- Sumber: 03-demand-forecasting-revenue/src/04_abc_xyz_and_forward_forecast.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH weeks AS (
    SELECT CAST(gs AS DATE) AS week_start
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-13', INTERVAL 7 DAY) t(gs)
),
cat_items AS (
    SELECT
        COALESCE(NULLIF(TRIM(p.category_en), ''), 'unknown') AS category,
        CAST(DATE_TRUNC('week', CAST(o.order_purchase_timestamp AS DATE)) AS DATE) AS week_start,
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        oi.order_id,
        (oi.price + oi.freight_value) AS total_gmv,
        oi.price AS item_gmv
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    LEFT JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
),
cat_list AS (
    SELECT DISTINCT category FROM cat_items
),
cat_week_grid AS (
    SELECT c.category, w.week_start,
           COALESCE(SUM(ci.total_gmv), 0) AS wk_gmv,
           COALESCE(COUNT(DISTINCT ci.order_id), 0) AS wk_orders
    FROM cat_list c
    CROSS JOIN weeks w
    LEFT JOIN cat_items ci ON c.category = ci.category AND w.week_start = ci.week_start
    GROUP BY 1, 2
),
cat_stats AS (
    SELECT
        category,
        ROUND(SUM(wk_gmv), 2) AS total_gmv,
        SUM(wk_orders) AS total_orders,
        ROUND(AVG(wk_gmv), 2) AS avg_wk_gmv,
        ROUND(STDDEV_SAMP(wk_gmv), 2) AS sd_wk_gmv,
        ROUND(STDDEV_SAMP(wk_gmv) / NULLIF(AVG(wk_gmv), 0), 3) AS cv_wk_gmv
    FROM cat_week_grid
    GROUP BY 1
),
growth_stats AS (
    SELECT
        category,
        ROUND(SUM(CASE WHEN order_date BETWEEN DATE '2017-07-01' AND DATE '2017-12-31' THEN total_gmv ELSE 0 END), 2) AS gmv_h2_2017,
        ROUND(SUM(CASE WHEN order_date BETWEEN DATE '2018-01-01' AND DATE '2018-06-30' THEN total_gmv ELSE 0 END), 2) AS gmv_h1_2018
    FROM cat_items
    GROUP BY 1
),
ranked AS (
    SELECT
        cs.*,
        gs.gmv_h2_2017,
        gs.gmv_h1_2018,
        ROUND(100.0 * (gs.gmv_h1_2018 - gs.gmv_h2_2017) / NULLIF(gs.gmv_h2_2017, 0), 1) AS h1_18_vs_h2_17_pct,
        ROUND(100.0 * cs.total_gmv / SUM(cs.total_gmv) OVER (), 2) AS gmv_share_pct,
        ROUND(100.0 * SUM(cs.total_gmv) OVER (ORDER BY cs.total_gmv DESC)
              / SUM(cs.total_gmv) OVER (), 2) AS cum_gmv_pct
    FROM cat_stats cs
    LEFT JOIN growth_stats gs ON cs.category = gs.category
)
SELECT
    category,
    total_gmv,
    total_orders,
    gmv_share_pct,
    cum_gmv_pct,
    avg_wk_gmv,
    sd_wk_gmv,
    cv_wk_gmv,
    gmv_h2_2017,
    gmv_h1_2018,
    h1_18_vs_h2_17_pct,
    CASE
        WHEN cum_gmv_pct <= 80.0 THEN 'A'
        WHEN cum_gmv_pct <= 95.0 THEN 'B'
        ELSE 'C'
    END AS abc_class,
    CASE
        WHEN cv_wk_gmv <= 0.55 THEN 'X'
        WHEN cv_wk_gmv <= 0.90 THEN 'Y'
        ELSE 'Z'
    END AS xyz_class
FROM ranked
ORDER BY total_gmv DESC;
