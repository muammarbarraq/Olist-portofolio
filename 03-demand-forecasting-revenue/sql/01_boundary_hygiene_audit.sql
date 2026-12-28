-- 01_boundary_hygiene_audit.sql
-- Sumber: 03-demand-forecasting-revenue/src/01_audit_and_timeseries.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH order_gmv AS (
    SELECT
        order_id,
        SUM(price) AS item_gmv,
        SUM(freight_value) AS freight_gmv,
        SUM(price + freight_value) AS total_gmv,
        COUNT(*) AS items_sold
    FROM order_items
    GROUP BY order_id
),
base AS (
    SELECT
        o.order_id,
        o.order_status,
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        COALESCE(og.total_gmv, 0) AS total_gmv,
        COALESCE(og.item_gmv, 0) AS item_gmv,
        COALESCE(og.items_sold, 0) AS items_sold
    FROM orders o
    LEFT JOIN order_gmv og ON o.order_id = og.order_id
)
SELECT
    CASE
        WHEN order_date < DATE '2017-01-09' THEN '1_left_tail_pre_2017_01_09'
        WHEN order_date > DATE '2018-08-19' THEN '3_right_tail_post_2018_08_19'
        ELSE '2_clean_active_window'
    END AS segment,
    COUNT(*) AS all_orders,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS deliv_orders,
    ROUND(SUM(CASE WHEN order_status = 'delivered' THEN total_gmv ELSE 0 END), 2) AS deliv_gmv,
    ROUND(SUM(CASE WHEN order_status = 'delivered' THEN item_gmv ELSE 0 END), 2) AS deliv_item_gmv,
    SUM(CASE WHEN order_status = 'delivered' THEN items_sold ELSE 0 END) AS deliv_items,
    MIN(order_date) AS min_date,
    MAX(order_date) AS max_date
FROM base
GROUP BY 1
ORDER BY 1;
