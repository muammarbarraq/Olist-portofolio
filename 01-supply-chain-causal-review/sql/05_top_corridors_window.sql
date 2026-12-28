-- 05_top_corridors_window.sql
-- Sumber: 01-supply-chain-causal-review/src/02_logistics_corridors.py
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
        SUM(freight_value) AS total_freight
    FROM order_items
    GROUP BY 1
),
clean_orders AS (
    SELECT
        o.order_id,
        s.seller_state,
        c.customer_state,
        s.seller_state || '->' || c.customer_state AS corridor,
        CASE WHEN s.seller_state = c.customer_state THEN 'Intra-State' ELSE 'Inter-State' END AS lane_type,
        ot.total_price,
        ot.total_freight,
        ot.total_price + ot.total_freight AS gmv,
        CASE WHEN ot.total_price > 0 THEN ot.total_freight / ot.total_price ELSE NULL END AS freight_ratio,
        EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0 AS total_lead_d,
        EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_delivered_carrier_date)) / 86400.0 AS carrier_transit_d,
        CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
        r.review_score,
        CASE WHEN r.review_score = 1 THEN 1 ELSE 0 END AS is_1star,
        CASE WHEN gs.lat IS NOT NULL AND gc.lat IS NOT NULL THEN
            6371.0 * 2.0 * ASIN(SQRT(
                POWER(SIN(RADIANS(gc.lat - gs.lat) / 2.0), 2) +
                COS(RADIANS(gs.lat)) * COS(RADIANS(gc.lat)) *
                POWER(SIN(RADIANS(gc.lng - gs.lng) / 2.0), 2)
            ))
        ELSE NULL END AS haversine_km
    FROM orders o
    INNER JOIN order_totals ot ON o.order_id = ot.order_id
    INNER JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
    INNER JOIN sellers s ON pi.seller_id = s.seller_id
    INNER JOIN customers c ON o.customer_id = c.customer_id
    LEFT JOIN geo_agg gs ON s.seller_zip_code_prefix = gs.geolocation_zip_code_prefix
    LEFT JOIN geo_agg gc ON c.customer_zip_code_prefix = gc.geolocation_zip_code_prefix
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
corridor_agg AS (
    SELECT
        corridor,
        lane_type,
        COUNT(*) AS orders,
        ROUND(SUM(gmv), 0) AS gmv_brl,
        ROUND(MEDIAN(haversine_km), 0) AS med_km,
        ROUND(MEDIAN(total_lead_d), 1) AS med_lead_d,
        ROUND(QUANTILE_CONT(total_lead_d, 0.90), 1) AS p90_lead_d,
        ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
        SUM(is_late) AS late_orders,
        ROUND(100.0 * SUM(total_freight) / SUM(total_price), 2) AS freight_ratio_pct,
        ROUND(AVG(review_score), 2) AS avg_review,
        ROUND(100.0 * AVG(is_1star), 2) AS pct_1star
    FROM clean_orders
    GROUP BY 1, 2
    HAVING COUNT(*) >= 500
),
ranked AS (
    SELECT
        *,
        DENSE_RANK() OVER (ORDER BY late_rate_pct DESC) AS late_rank,
        ROUND(100.0 * PERCENT_RANK() OVER (ORDER BY late_rate_pct ASC), 1) AS late_pct_rank,
        ROUND(100.0 * late_orders / (SELECT SUM(is_late) FROM clean_orders), 2) AS pct_of_nat_late,
        ROUND(100.0 * SUM(late_orders) OVER (ORDER BY late_orders DESC) / (SELECT SUM(is_late) FROM clean_orders), 2) AS cum_nat_late_share_by_vol
    FROM corridor_agg
)
SELECT * FROM ranked
ORDER BY late_rate_pct DESC
