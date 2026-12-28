-- 07_causal_modeling_extract.sql
-- Sumber: 01-supply-chain-causal-review/src/03_causal_review_modeling.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH primary_item AS (
    SELECT
        oi.order_id,
        oi.product_id,
        oi.seller_id,
        ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT
        order_id,
        COUNT(*) AS item_count,
        SUM(price) AS total_price,
        SUM(freight_value) AS total_freight,
        MAX(shipping_limit_date) AS shipping_limit_date
    FROM order_items
    GROUP BY 1
)
SELECT
    o.order_id,
    r.review_score,
    CASE WHEN r.review_score = 1 THEN 1 ELSE 0 END AS is_1star,
    CASE WHEN r.review_score = 5 THEN 1 ELSE 0 END AS is_5star,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0 AS actual_lead_d,
    EXTRACT(EPOCH FROM (o.order_estimated_delivery_date - o.order_purchase_timestamp)) / 86400.0 AS promised_lead_d,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0 AS delay_days,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
    GREATEST(0.0, EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0) AS delay_pos_days,
    CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END AS seller_breach,
    ot.item_count,
    ot.total_price,
    ot.total_freight,
    ot.total_freight / NULLIF(ot.total_price, 0) AS freight_ratio,
    c.customer_state,
    s.seller_state,
    COALESCE(p.category_en, 'other') AS category_en
FROM orders o
INNER JOIN reviews r ON o.order_id = r.order_id
INNER JOIN order_totals ot ON o.order_id = ot.order_id
INNER JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
INNER JOIN customers c ON o.customer_id = c.customer_id
INNER JOIN sellers s ON pi.seller_id = s.seller_id
LEFT JOIN products p ON pi.product_id = p.product_id
WHERE o.order_status = 'delivered'
  AND o.order_approved_at IS NOT NULL
  AND o.order_delivered_carrier_date IS NOT NULL
  AND o.order_delivered_customer_date IS NOT NULL
  AND o.order_estimated_delivery_date IS NOT NULL
  AND o.order_approved_at >= o.order_purchase_timestamp
  AND o.order_delivered_carrier_date >= o.order_approved_at
  AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
