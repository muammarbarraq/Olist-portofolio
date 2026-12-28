-- 03_leadtime_root_cause.sql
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
        MAX(oi.shipping_limit_date) AS shipping_limit_date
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
        EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) / 86400.0 AS s1,
        EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at)) / 86400.0 AS s2,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date)) / 86400.0 AS s3,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_purchase_timestamp)) / 86400.0 AS tot,
        EXTRACT(EPOCH FROM (order_estimated_delivery_date - order_purchase_timestamp)) / 86400.0 AS prom,
        EXTRACT(EPOCH FROM (order_delivered_customer_date - order_estimated_delivery_date)) / 86400.0 AS diff,
        CASE WHEN order_delivered_carrier_date > shipping_limit_date THEN 1 ELSE 0 END AS breach,
        CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END AS late,
        GREATEST(0.0, EXTRACT(EPOCH FROM (order_delivered_carrier_date - shipping_limit_date)) / 86400.0) AS breach_excess
    FROM order_ship
)
SELECT
    COUNT(*) AS n_clean,
    ROUND(AVG(s1), 2) AS mean_s1, ROUND(MEDIAN(s1), 2) AS med_s1, ROUND(QUANTILE_CONT(s1, 0.90), 2) AS p90_s1,
    ROUND(AVG(s2), 2) AS mean_s2, ROUND(MEDIAN(s2), 2) AS med_s2, ROUND(QUANTILE_CONT(s2, 0.90), 2) AS p90_s2,
    ROUND(AVG(s3), 2) AS mean_s3, ROUND(MEDIAN(s3), 2) AS med_s3, ROUND(QUANTILE_CONT(s3, 0.90), 2) AS p90_s3,
    ROUND(AVG(tot), 2) AS mean_tot, ROUND(MEDIAN(tot), 2) AS med_tot, ROUND(QUANTILE_CONT(tot, 0.90), 2) AS p90_tot,
    ROUND(AVG(prom), 2) AS mean_prom, ROUND(MEDIAN(prom), 2) AS med_prom,
    ROUND(AVG(diff), 2) AS mean_diff, ROUND(MEDIAN(diff), 2) AS med_diff,
    ROUND(100.0 * AVG(late), 2) AS late_rate_pct,
    SUM(late) AS late_orders,
    ROUND(100.0 * AVG(breach), 2) AS breach_rate_pct,
    SUM(breach) AS breach_orders,
    ROUND(100.0 * SUM(CASE WHEN breach = 1 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(breach), 0), 2) AS late_rate_given_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 0 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN breach = 0 THEN 1 ELSE 0 END), 0), 2) AS late_rate_given_no_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 1 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(late), 0), 2) AS share_late_with_breach,
    ROUND(100.0 * SUM(CASE WHEN breach = 0 AND late = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(late), 0), 2) AS share_late_carrier_only,
    -- Of late orders WITH seller breach, how many would have been ON-TIME if seller handed off on shipping_limit_date?
    SUM(CASE WHEN breach = 1 AND late = 1 AND (diff - breach_excess) <= 0 THEN 1 ELSE 0 END) AS late_caused_purely_by_seller,
    SUM(CASE WHEN breach = 1 AND late = 1 AND (diff - breach_excess) > 0 THEN 1 ELSE 0 END) AS late_caused_by_both
FROM stages
