-- 10_order_level_simulation_extract.sql
-- Sumber: 01-supply-chain-causal-review/src/04_seller_sla_and_simulation.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH primary_item AS (
    SELECT oi.order_id, oi.seller_id,
           ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT order_id, SUM(price) AS total_price, SUM(freight_value) AS total_freight,
           MAX(shipping_limit_date) AS shipping_limit_date
    FROM order_items GROUP BY 1
)
SELECT
    o.order_id,
    pi.seller_id,
    s.seller_state,
    c.customer_state,
    ot.total_price,
    ot.total_freight,
    ot.total_price + ot.total_freight AS gmv,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0 AS actual_lead_d,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0 AS delay_days,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
    CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END AS is_breach,
    GREATEST(0.0, EXTRACT(EPOCH FROM (o.order_delivered_carrier_date - ot.shipping_limit_date)) / 86400.0) AS breach_excess_d,
    r.review_score,
    CASE WHEN r.review_score = 1 THEN 1 ELSE 0 END AS is_1star
FROM orders o
INNER JOIN order_totals ot ON o.order_id = ot.order_id
INNER JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
INNER JOIN sellers s ON pi.seller_id = s.seller_id
INNER JOIN customers c ON o.customer_id = c.customer_id
LEFT JOIN reviews r ON o.order_id = r.order_id
WHERE o.order_status = 'delivered'
  AND o.order_approved_at IS NOT NULL
  AND o.order_delivered_carrier_date IS NOT NULL
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL
  AND o.order_approved_at >= o.order_purchase_timestamp
  AND o.order_delivered_carrier_date >= o.order_approved_at
  AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
