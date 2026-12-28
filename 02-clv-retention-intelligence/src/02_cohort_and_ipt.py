import json
import os
import duckdb
import pandas as pd
import numpy as np


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. Monthly Acquisition Cohort Retention Matrix (Jan 2017 - Aug 2018)
q_cohort = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        DATE_TRUNC('month', CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS order_month,
        SUM(oi.price + oi.freight_value) AS order_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3, 4
),
first_order AS (
    SELECT
        customer_unique_id,
        MIN(order_month) AS cohort_month,
        MIN(purchase_ts) AS first_purchase_ts
    FROM delivered_orders
    GROUP BY customer_unique_id
),
cohort_activity AS (
    SELECT
        f.cohort_month,
        CAST(DATE_DIFF('month', f.cohort_month, d.order_month) AS INTEGER) AS month_offset,
        COUNT(DISTINCT d.customer_unique_id) AS active_customers,
        COUNT(DISTINCT d.order_id) AS orders_in_month,
        SUM(d.order_gmv) AS gmv_in_month
    FROM delivered_orders d
    JOIN first_order f ON d.customer_unique_id = f.customer_unique_id
    WHERE f.cohort_month >= TIMESTAMP '2017-01-01'
      AND f.cohort_month <= TIMESTAMP '2018-08-01'
    GROUP BY 1, 2
),
cohort_sizes AS (
    SELECT
        cohort_month,
        active_customers AS cohort_size,
        gmv_in_month AS m0_gmv
    FROM cohort_activity
    WHERE month_offset = 0
)
SELECT
    STRFTIME(a.cohort_month, '%Y-%m') AS cohort_ym,
    s.cohort_size,
    a.month_offset,
    a.active_customers,
    ROUND(100.0 * a.active_customers / s.cohort_size, 3) AS retention_pct,
    ROUND(a.gmv_in_month, 2) AS gmv_in_month,
    ROUND(a.gmv_in_month / s.cohort_size, 2) AS rev_per_acq_cust,
    ROUND(SUM(a.gmv_in_month) OVER (
        PARTITION BY a.cohort_month ORDER BY a.month_offset
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) / s.cohort_size, 2) AS cum_rev_per_acq_cust
FROM cohort_activity a
JOIN cohort_sizes s ON a.cohort_month = s.cohort_month
WHERE a.month_offset BETWEEN 0 AND 12
ORDER BY a.cohort_month, a.month_offset;
"""
cohort_df = con.execute(q_cohort).df()
cohort_df.to_csv(OUT_DIR / "cohort_retention_long.csv", index=False)

# Pivot retention matrix
ret_piv = cohort_df.pivot(index="cohort_ym", columns="month_offset", values="retention_pct")
cum_piv = cohort_df.pivot(index="cohort_ym", columns="month_offset", values="cum_rev_per_acq_cust")
ret_piv.to_csv(OUT_DIR / "cohort_retention_matrix.csv")
cum_piv.to_csv(OUT_DIR / "cohort_cum_rev_matrix.csv")

# Weighted average retention across cohorts that have matured to each offset M+k (up to 2018-08)
max_month = pd.Timestamp("2018-08-01")
cohort_df["cohort_dt"] = pd.to_datetime(cohort_df["cohort_ym"] + "-01")
cohort_df["max_observable_offset"] = (
    (max_month.year - cohort_df["cohort_dt"].dt.year) * 12
    + (max_month.month - cohort_df["cohort_dt"].dt.month)
)

# Build complete grid for matured cohorts so 0-activity months are included properly
matured_stats = []
sizes = cohort_df[cohort_df["month_offset"] == 0][["cohort_ym", "cohort_dt", "cohort_size", "max_observable_offset"]].copy()
for k in range(0, 13):
    elig = sizes[sizes["max_observable_offset"] >= k]
    act = cohort_df[(cohort_df["month_offset"] == k) & (cohort_df["cohort_ym"].isin(elig["cohort_ym"]))]
    total_size = elig["cohort_size"].sum()
    total_active = act["active_customers"].sum()
    total_gmv = act["gmv_in_month"].sum()
    matured_stats.append({
        "month_offset": k,
        "eligible_cohorts": len(elig),
        "eligible_customers": int(total_size),
        "active_customers": int(total_active),
        "weighted_retention_pct": round(100.0 * total_active / total_size, 3) if total_size else 0.0,
        "incremental_rev_per_cust": round(total_gmv / total_size, 2) if total_size else 0.0,
    })
matured_df = pd.DataFrame(matured_stats)
matured_df["cum_rev_per_cust"] = matured_df["incremental_rev_per_cust"].cumsum().round(2)
matured_df["rev_multiplier_vs_m0"] = (matured_df["cum_rev_per_cust"] / matured_df.loc[0, "cum_rev_per_cust"]).round(4)
matured_df.to_csv(OUT_DIR / "cohort_weighted_curve.csv", index=False)
print("=== WEIGHTED COHORT RETENTION & CUMULATIVE REVENUE CURVE (M+0 to M+12) ===")
print(matured_df.to_string(index=False))

# 2. Inter-Purchase Time (IPT) using SQL LAG() Window Function
q_ipt = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        SUM(oi.price + oi.freight_value) AS order_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3
),
sequenced AS (
    SELECT
        customer_unique_id,
        order_id,
        purchase_ts,
        order_gmv,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS order_seq,
        LAG(purchase_ts) OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS prev_purchase_ts
    FROM delivered_orders
)
SELECT
    customer_unique_id,
    order_id,
    order_seq,
    purchase_ts,
    prev_purchase_ts,
    order_gmv,
    EXTRACT(EPOCH FROM (purchase_ts - prev_purchase_ts)) / 86400.0 AS ipt_days
FROM sequenced
WHERE order_seq >= 2;
"""
ipt_df = con.execute(q_ipt).df()
ipt_df.to_csv(OUT_DIR / "ipt_transitions.csv", index=False)

def summarize_ipt(sub, label):
    s = sub["ipt_days"]
    return {
        "segment": label,
        "n_transitions": int(len(s)),
        "mean_days": round(float(s.mean()), 2),
        "median_days": round(float(s.median()), 2),
        "p25_days": round(float(s.quantile(0.25)), 2),
        "p75_days": round(float(s.quantile(0.75)), 2),
        "p90_days": round(float(s.quantile(0.90)), 2),
    }

ipt_summary = [
    summarize_ipt(ipt_df[ipt_df["order_seq"] == 2], "Order 1 -> 2 (All incl. Same-Day)"),
    summarize_ipt(ipt_df[(ipt_df["order_seq"] == 2) & (ipt_df["ipt_days"] > 1.0)], "Order 1 -> 2 (True Repeat >24h)"),
    summarize_ipt(ipt_df[ipt_df["order_seq"] == 3], "Order 2 -> 3 (All incl. Same-Day)"),
    summarize_ipt(ipt_df[(ipt_df["order_seq"] == 3) & (ipt_df["ipt_days"] > 1.0)], "Order 2 -> 3 (True Repeat >24h)"),
    summarize_ipt(ipt_df[ipt_df["ipt_days"] > 1.0], "All Transitions (True Repeat >24h)"),
]
ipt_sum_df = pd.DataFrame(ipt_summary)
print("\n=== INTER-PURCHASE TIME (IPT) SUMMARY ===")
print(ipt_sum_df.to_string(index=False))

# IPT Window Buckets for Order 1 -> 2 (both all & true repeat >24h)
o12 = ipt_df[ipt_df["order_seq"] == 2].copy()
bins = [-0.001, 1.0, 7.0, 30.0, 60.0, 90.0, 180.0, 9999.0]
labels = ["<=1 Hari (Same-Day)", "2-7 Hari", "8-30 Hari", "31-60 Hari", "61-90 Hari", "91-180 Hari", ">180 Hari"]
o12["window_bucket"] = pd.cut(o12["ipt_days"], bins=bins, labels=labels)
bucket_df = o12.groupby("window_bucket", observed=False).agg(
    transitions=("order_id", "count"),
    avg_order2_gmv=("order_gmv", "mean")
).reset_index()
bucket_df["pct_all_repeats"] = (100.0 * bucket_df["transitions"] / bucket_df["transitions"].sum()).round(2)
true_total = o12[o12["ipt_days"] > 1.0].shape[0]
bucket_df["pct_true_repeats"] = np.where(
    bucket_df["window_bucket"] == "<=1 Hari (Same-Day)",
    0.0,
    (100.0 * bucket_df["transitions"] / true_total).round(2)
)
bucket_df["cum_pct_true_repeats"] = bucket_df["pct_true_repeats"].cumsum().round(2)
bucket_df["avg_order2_gmv"] = bucket_df["avg_order2_gmv"].round(2)
bucket_df.to_csv(OUT_DIR / "ipt_buckets_o12.csv", index=False)
print("\n=== ORDER 1 -> 2 GOLDEN RE-ENGAGEMENT WINDOWS ===")
print(bucket_df.to_string(index=False))

with open(OUT_DIR / "02_cohort_ipt_summary.json", "w") as f:
    json.dump({
        "weighted_curve": matured_stats,
        "ipt_summary": ipt_summary,
        "ipt_buckets_o12": bucket_df.to_dict(orient="records"),
    }, f, indent=2, default=str)
print("\nSaved 02_cohort_ipt_summary.json")
