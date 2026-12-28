-- 02_leadtime_decomposition.sql
-- Sumber: 01-supply-chain-causal-review/src/01_audit_and_leadtime.py
-- Dialek: DuckDB SQL (CTE, window functions, generate_series bila relevan)

WITH order_ship AS (
    SELECT
        o.order_id,
        o.order_purchase_timestamp,
        o.order_approved_at,
        o.order_delivered_carrier_date,
        o.order_delivered_customer_date,
        o.order_estimated_delivery_date,
        MAX(oi.shipping_limit_date) AS shipping_limit_date,
        SUM(oi.price) AS total_price,
        SUM(oi.freight_value) AS total_freight
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL
      AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL
      AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
    GROUP BY 1,2,3,4,5,6
),
stages AS (
    SELECT
        order_id,
        EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) / 86400.0 AS stage1_approval_d,
        EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at)) / 86400.0 AS stage2_seller_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date)) / 86400.0 AS stage3_carrier_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS total_lead_d,
        EXTRACT(EPOCH FROM (order_estimated_delivery_date - order_purchase_timestamp)) / 86400.0 AS promised_lead_d,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS delay_vs_est_d,
        CASE WHEN order_delivered_carrier_date > shipping_limit_date THEN 1 ELSE 0 END AS seller_sla_breach,
        GREATEST(0.0, EXTRACT(EPOCH FROM (order_delivered_carrier_date - shipping_limit_date)) / 86400.0) AS seller_breach_excess_d,
        CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
        total_price,
        total_freight
    FROM order_ship
),
summary AS (
    SELECT
        CASE WHEN is_late = 1 THEN 'Terlambat (Late)' ELSE 'Tepat Waktu (On-Time)' END AS delivery_group,
        COUNT(*) AS orders,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
        ROUND(AVG(stage1_approval_d), 2) AS mean_s1_approval,
        ROUND(MEDIAN(stage1_approval_d), 2) AS med_s1_approval,
        ROUND(QUANTILE_CONT(stage1_approval_d, 0.90), 2) AS p90_s1_approval,
        ROUND(AVG(stage2_seller_d), 2) AS mean_s2_seller,
        ROUND(MEDIAN(stage2_seller_d), 2) AS med_s2_seller,
        ROUND(QUANTILE_CONT(stage2_seller_d, 0.90), 2) AS p90_s2_seller,
        ROUND(AVG(stage3_carrier_d), 2) AS mean_s3_carrier,
        ROUND(MEDIAN(stage3_carrier_d), 2) AS med_s3_carrier,
        ROUND(QUANTILE_CONT(stage3_carrier_d, 0.90), 2) AS p90_s3_carrier,
        ROUND(AVG(total_lead_d), 2) AS mean_total_lead,
        ROUND(MEDIAN(total_lead_d), 2) AS med_total_lead,
        ROUND(QUANTILE_CONT(total_lead_d, 0.90), 2) AS p90_total_lead,
        ROUND(AVG(promised_lead_d), 2) AS mean_promised_lead,
        ROUND(AVG(delay_vs_est_d), 2) AS mean_delay_vs_est,
        ROUND(MEDIAN(delay_vs_est_d), 2) AS med_delay_vs_est,
        ROUND(100.0 * AVG(seller_sla_breach), 2) AS seller_breach_rate_pct
    FROM stages
    GROUP BY 1
)
SELECT * FROM summary
