-- 01_data_audit.sql
-- Sumber: 01-supply-chain-causal-review/src/01_audit_and_leadtime.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH order_agg AS (
    SELECT
        o.order_id,
        o.customer_id,
        o.order_status,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        MIN(oi.shipping_limit_date) AS min_shipping_limit,
        MAX(oi.shipping_limit_date) AS max_shipping_limit,
        COUNT(oi.order_item_id) AS item_count,
        COUNT(DISTINCT oi.seller_id) AS seller_count,
        SUM(oi.price) AS total_price,
        SUM(oi.freight_value) AS total_freight
    FROM orders o
    LEFT JOIN order_items oi ON o.order_id = oi.order_id
    GROUP BY 1,2,3,4,5,6,7,8
)
SELECT
    COUNT(*) AS total_orders,
    SUM(CASE WHEN order_status = 'delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at IS NULL THEN 1 ELSE 0 END) AS deliv_missing_approved,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_carrier_date IS NULL THEN 1 ELSE 0 END) AS deliv_missing_carrier,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_customer_date IS NULL THEN 1 ELSE 0 END) AS deliv_missing_customer,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at IS NOT NULL AND order_delivered_carrier_date IS NOT NULL
             AND order_delivered_customer_date IS NOT NULL THEN 1 ELSE 0 END) AS deliv_complete_ts,
    SUM(CASE WHEN order_status = 'delivered' AND order_approved_at < order_purchase_timestamp THEN 1 ELSE 0 END) AS anom_approved_before_purchase,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_carrier_date < order_approved_at THEN 1 ELSE 0 END) AS anom_carrier_before_approved,
    SUM(CASE WHEN order_status = 'delivered' AND order_delivered_customer_date < order_delivered_carrier_date THEN 1 ELSE 0 END) AS anom_customer_before_carrier,
    SUM(CASE WHEN order_status = 'delivered' AND seller_count > 1 THEN 1 ELSE 0 END) AS deliv_multi_seller,
    SUM(CASE WHEN order_status = 'delivered' AND item_count > 1 THEN 1 ELSE 0 END) AS deliv_multi_item
FROM order_agg
