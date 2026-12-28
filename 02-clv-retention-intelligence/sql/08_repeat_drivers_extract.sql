-- 08_repeat_drivers_extract.sql
-- Sumber: 02-clv-retention-intelligence/src/03_rfm_and_drivers.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        oi.main_category,
        oi.order_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN (
        SELECT
            oi.order_id,
            SUM(oi.price + oi.freight_value) AS order_gmv,
            ARG_MAX(COALESCE(pr.category_en, pr.product_category_name, 'unknown'), oi.price) AS main_category
        FROM order_items oi
        LEFT JOIN products pr ON oi.product_id = pr.product_id
        GROUP BY oi.order_id
    ) oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
),
seq AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS rn,
        MIN(purchase_ts) OVER (PARTITION BY customer_unique_id) AS first_ts,
        ARG_MIN(main_category, purchase_ts) OVER (PARTITION BY customer_unique_id) AS first_cat
    FROM delivered_orders
)
SELECT
    customer_unique_id,
    MAX(CASE WHEN rn >= 2 THEN 1 ELSE 0 END) AS has_any_repeat,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24 THEN 1 ELSE 0 END) AS has_true_repeat_gt24h,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 86400.0 <= 180 THEN 1 ELSE 0 END) AS has_true_repeat_180d,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND main_category = first_cat THEN 1 ELSE 0 END) AS has_same_cat_repeat,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND main_category <> first_cat THEN 1 ELSE 0 END) AS has_cross_cat_repeat
FROM seq
GROUP BY customer_unique_id;
