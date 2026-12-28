-- 09_top_breach_sellers.sql
-- Sumber: 01-supply-chain-causal-review/src/04_seller_sla_and_simulation.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH primary_item AS (
    SELECT oi.order_id, oi.seller_id,
           ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT order_id, MAX(shipping_limit_date) AS shipping_limit_date, SUM(price+freight_value) AS gmv
    FROM order_items GROUP BY 1
),
clean_orders AS (
    SELECT o.order_id, pi.seller_id, s.seller_state, ot.gmv,
           CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END AS is_breach,
           CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late
    FROM orders o
    INNER JOIN order_totals ot ON o.order_id = ot.order_id
    INNER JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
    INNER JOIN sellers s ON pi.seller_id = s.seller_id
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL
      AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
),
sa AS (
    SELECT seller_id, seller_state, COUNT(*) AS orders, SUM(is_breach) AS breaches,
           ROUND(100.0*AVG(is_breach), 2) AS breach_pct, SUM(is_late) AS late_orders,
           ROUND(100.0*AVG(is_late), 2) AS late_pct, ROUND(SUM(gmv), 0) AS gmv_brl
    FROM clean_orders GROUP BY 1, 2
),
rk AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY breaches DESC) AS rn,
           ROUND(100.0 * SUM(breaches) OVER (ORDER BY breaches DESC) / SUM(breaches) OVER (), 2) AS cum_breach_pct
    FROM sa
)
SELECT * FROM rk WHERE rn <= 15
