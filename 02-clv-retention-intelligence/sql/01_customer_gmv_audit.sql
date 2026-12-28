-- 01_customer_gmv_audit.sql
-- Sumber: 02-clv-retention-intelligence/src/01_audit_and_pareto.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH order_gmv AS (
    SELECT
        o.order_id,
        o.customer_id,
        c.customer_unique_id,
        o.order_status,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
        COALESCE(oi.item_gmv, 0) AS item_gmv,
        COALESCE(oi.freight_total, 0) AS freight_total,
        COALESCE(oi.item_gmv + oi.freight_total, 0) AS order_total_gmv,
        COALESCE(p.payment_total, 0) AS payment_total
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    LEFT JOIN (
        SELECT order_id, SUM(price) AS item_gmv, SUM(freight_value) AS freight_total
        FROM order_items GROUP BY order_id
    ) oi ON o.order_id = oi.order_id
    LEFT JOIN (
        SELECT order_id, SUM(payment_value) AS payment_total
        FROM payments GROUP BY order_id
    ) p ON o.order_id = p.order_id
)
SELECT
    COUNT(*) AS total_orders_all,
    COUNT(DISTINCT customer_id) AS distinct_customer_id_all,
    COUNT(DISTINCT customer_unique_id) AS distinct_unique_customers_all,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    COUNT(DISTINCT CASE WHEN order_status = 'delivered' THEN customer_id END) AS delivered_customer_id,
    COUNT(DISTINCT CASE WHEN order_status = 'delivered' THEN customer_unique_id END) AS delivered_unique_customers,
    SUM(CASE WHEN order_status = 'delivered' THEN order_total_gmv ELSE 0 END) AS delivered_total_gmv,
    SUM(CASE WHEN order_status = 'delivered' THEN item_gmv ELSE 0 END) AS delivered_item_gmv,
    MIN(CASE WHEN order_status = 'delivered' THEN purchase_ts END) AS min_delivered_purchase_ts,
    MAX(CASE WHEN order_status = 'delivered' THEN purchase_ts END) AS max_delivered_purchase_ts
FROM order_gmv;
