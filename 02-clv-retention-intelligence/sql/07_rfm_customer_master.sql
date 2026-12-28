-- 07_rfm_customer_master.sql
-- Sumber: 02-clv-retention-intelligence/src/03_rfm_and_drivers.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        c.customer_state,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
        CAST(o.order_estimated_delivery_date AS TIMESTAMP) AS est_ts,
        CASE
            WHEN o.order_delivered_customer_date IS NOT NULL
             AND o.order_estimated_delivery_date IS NOT NULL
             AND CAST(o.order_delivered_customer_date AS TIMESTAMP) > CAST(o.order_estimated_delivery_date AS TIMESTAMP)
            THEN 1 ELSE 0
        END AS is_late,
        oi.order_gmv,
        oi.item_gmv,
        oi.main_category,
        r.review_score,
        p.main_payment_type,
        p.max_installments
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN (
        SELECT
            oi.order_id,
            SUM(oi.price + oi.freight_value) AS order_gmv,
            SUM(oi.price) AS item_gmv,
            ARG_MAX(COALESCE(pr.category_en, pr.product_category_name, 'unknown'), oi.price) AS main_category
        FROM order_items oi
        LEFT JOIN products pr ON oi.product_id = pr.product_id
        GROUP BY oi.order_id
    ) oi ON o.order_id = oi.order_id
    LEFT JOIN (
        SELECT order_id, AVG(review_score) AS review_score
        FROM reviews
        GROUP BY order_id
    ) r ON o.order_id = r.order_id
    LEFT JOIN (
        SELECT
            order_id,
            ARG_MAX(payment_type, payment_value) AS main_payment_type,
            MAX(payment_installments) AS max_installments
        FROM payments
        GROUP BY order_id
    ) p ON o.order_id = p.order_id
    WHERE o.order_status = 'delivered'
),
snap AS (
    SELECT MAX(purchase_ts) + INTERVAL 1 DAY AS snapshot_ts FROM delivered_orders
),
cust_rfm AS (
    SELECT
        d.customer_unique_id,
        ARG_MIN(d.customer_state, d.purchase_ts) AS first_state,
        MIN(d.purchase_ts) AS first_purchase_ts,
        MAX(d.purchase_ts) AS last_purchase_ts,
        EXTRACT(EPOCH FROM (s.snapshot_ts - MAX(d.purchase_ts))) / 86400.0 AS recency_days,
        COUNT(DISTINCT d.order_id) AS frequency,
        SUM(d.order_gmv) AS monetary,
        AVG(d.order_gmv) AS aov,
        AVG(d.review_score) AS avg_review_score,
        AVG(d.is_late) AS late_rate,
        ARG_MIN(d.main_category, d.purchase_ts) AS first_category,
        ARG_MAX(d.main_category, d.order_gmv) AS top_category,
        ARG_MIN(d.order_gmv, d.purchase_ts) AS first_order_gmv,
        ARG_MIN(d.review_score, d.purchase_ts) AS first_review_score,
        ARG_MIN(d.is_late, d.purchase_ts) AS first_is_late,
        ARG_MIN(d.main_payment_type, d.purchase_ts) AS first_payment_type,
        ARG_MIN(d.max_installments, d.purchase_ts) AS first_installments,
        EXTRACT(EPOCH FROM (MAX(d.purchase_ts) - MIN(d.purchase_ts))) / 86400.0 AS lifespan_days
    FROM delivered_orders d
    CROSS JOIN snap s
    GROUP BY d.customer_unique_id, s.snapshot_ts
)
SELECT
    *,
    NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
    CASE
        WHEN frequency = 1 THEN 1
        WHEN frequency = 2 THEN 3
        ELSE 5
    END AS f_score,
    NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
FROM cust_rfm;
