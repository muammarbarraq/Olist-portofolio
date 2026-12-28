-- 08_seller_sla_segmentation.sql
-- Sumber: 01-supply-chain-causal-review/src/04_seller_sla_and_simulation.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH primary_item AS (
    SELECT
        oi.order_id,
        oi.seller_id,
        ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT
        order_id,
        SUM(price) AS total_price,
        SUM(freight_value) AS total_freight,
        MAX(shipping_limit_date) AS shipping_limit_date
    FROM order_items
    GROUP BY 1
),
clean_orders AS (
    SELECT
        o.order_id,
        pi.seller_id,
        s.seller_state,
        c.customer_state,
        ot.total_price + ot.total_freight AS gmv,
        ot.total_price,
        ot.total_freight,
        CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END AS is_breach,
        GREATEST(0.0, EXTRACT(EPOCH FROM (o.order_delivered_carrier_date - ot.shipping_limit_date)) / 86400.0) AS breach_excess_d,
        CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
        EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0 AS delay_days,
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
),
seller_agg AS (
    SELECT
        seller_id,
        seller_state,
        COUNT(*) AS orders,
        ROUND(SUM(gmv), 2) AS gmv_brl,
        SUM(is_breach) AS breach_orders,
        ROUND(100.0 * AVG(is_breach), 2) AS breach_rate_pct,
        SUM(is_late) AS late_orders,
        ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
        ROUND(AVG(review_score), 3) AS avg_review,
        ROUND(100.0 * AVG(is_1star), 2) AS pct_1star
    FROM clean_orders
    GROUP BY 1, 2
),
segmented AS (
    SELECT
        *,
        CASE
            WHEN orders < 10 THEN '5_Low Volume (<10)'
            WHEN breach_rate_pct >= 25.0 THEN '1_Critical Risk (>=25% Breach)'
            WHEN breach_rate_pct >= 10.0 THEN '2_High Risk (10-25% Breach)'
            WHEN breach_rate_pct >= 5.0  THEN '3_Watchlist (5-10% Breach)'
            ELSE '4_Healthy (<5% Breach)'
        END AS risk_tier,
        DENSE_RANK() OVER (ORDER BY breach_orders DESC) AS breach_vol_rank,
        ROUND(100.0 * SUM(breach_orders) OVER (ORDER BY breach_orders DESC, seller_id ASC)
              / NULLIF(SUM(breach_orders) OVER (), 0), 2) AS cum_breach_share_pct
    FROM seller_agg
)
SELECT
    risk_tier,
    COUNT(*) AS sellers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS seller_share_pct,
    SUM(orders) AS total_orders,
    ROUND(100.0 * SUM(orders) / SUM(SUM(orders)) OVER (), 2) AS order_share_pct,
    ROUND(SUM(gmv_brl), 0) AS gmv_brl,
    SUM(breach_orders) AS total_breaches,
    ROUND(100.0 * SUM(breach_orders) / SUM(SUM(breach_orders)) OVER (), 2) AS breach_share_pct,
    ROUND(100.0 * SUM(breach_orders) / SUM(orders), 2) AS tier_breach_rate_pct,
    SUM(late_orders) AS total_late,
    ROUND(100.0 * SUM(late_orders) / SUM(orders), 2) AS tier_late_rate_pct,
    ROUND(SUM(avg_review * orders) / SUM(orders), 3) AS w_avg_review,
    ROUND(SUM(pct_1star * orders) / SUM(orders), 2) AS w_pct_1star
FROM segmented
GROUP BY 1
ORDER BY 1
