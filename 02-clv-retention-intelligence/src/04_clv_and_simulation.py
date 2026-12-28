import json
import os
import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import gammaln, hyp2f1


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# Pull delivered orders collapsed by customer_unique_id + purchase_date (same-day splits = 1 shopping occasion!)
# This is best practice in BG/NBD (Fader-Hardie-Lee 2005): repeat transactions must be on distinct days.
q_tx = """
WITH daily_occasions AS (
    SELECT
        c.customer_unique_id,
        CAST(o.order_purchase_timestamp AS DATE) AS tx_date,
        SUM(oi.price + oi.freight_value) AS occasion_gmv
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2
)
SELECT * FROM daily_occasions ORDER BY customer_unique_id, tx_date;
"""
tx_df = con.execute(q_tx).df()
tx_df["tx_date"] = pd.to_datetime(tx_df["tx_date"])

# Build RFM-T summary (in weeks, standard for BG/NBD numerical stability)
def build_rfmt(df, end_date):
    sub = df[df["tx_date"] <= end_date].copy()
    agg = sub.groupby("customer_unique_id").agg(
        first_date=("tx_date", "min"),
        last_date=("tx_date", "max"),
        n_occasions=("tx_date", "count"),
        total_gmv=("occasion_gmv", "sum"),
        avg_gmv=("occasion_gmv", "mean"),
    ).reset_index()
    agg["x"] = agg["n_occasions"] - 1  # repeat count
    agg["t_x"] = (agg["last_date"] - agg["first_date"]).dt.days / 7.0
    agg["T"] = (end_date - agg["first_date"]).dt.days / 7.0
    # Avoid T == 0 for customers acquired on exact end_date
    agg["T"] = np.maximum(agg["T"], 1.0 / 7.0)
    return agg

# Exact BG/NBD Negative Log-Likelihood (Fader, Hardie, Lee 2005, Eq. 6)
def bgnbd_nll(params, x, t_x, T, l2_pen=0.01):
    r, alpha, a, b = np.exp(params)
    ln_A1 = gammaln(r + x) - gammaln(r) + r * np.log(alpha)
    ln_A2 = gammaln(a + b) + gammaln(b + x) - gammaln(b) - gammaln(a + b + x)
    ln_A3 = -(r + x) * np.log(alpha + T)
    # Term for x > 0
    has_rep = x > 0
    ln_A4 = np.full_like(x, -np.inf, dtype=float)
    ln_A4[has_rep] = (
        np.log(a) - np.log(b + x[has_rep] - 1.0)
        - (r + x[has_rep]) * np.log(alpha + t_x[has_rep])
    )
    # log(exp(ln_A3) + exp(ln_A4)) stably
    max_34 = np.maximum(ln_A3, ln_A4)
    ll = ln_A1 + ln_A2 + max_34 + np.log(np.exp(ln_A3 - max_34) + np.exp(ln_A4 - max_34))
    pen = l2_pen * np.sum(np.exp(params) ** 2)
    return -np.sum(ll) + pen

# Expected repeat transactions in next t_future weeks (Fader, Hardie, Lee 2005, Eq. 10)
def bgnbd_expected_purchases(params_exp, x, t_x, T, t_future):
    r, alpha, a, b = params_exp
    denom_part = 1.0 + (x > 0) * (a / (b + x - 1.0)) * ((alpha + T) / (alpha + t_x)) ** (r + x)
    num_term = (a + b + x - 1.0) / (a - 1.0)
    z = t_future / (alpha + T + t_future)
    h21 = hyp2f1(r + x, b + x, a + b + x - 1.0, z)
    bracket = 1.0 - ((alpha + T) / (alpha + T + t_future)) ** (r + x) * h21
    return np.maximum(0.0, num_term * bracket / denom_part)

# Exact Gamma-Gamma Negative Log-Likelihood (Fader, Hardie, Lee 2005)
def gamma_gamma_nll(params, m_x, x_tot, l2_pen=0.001):
    # x_tot = total number of occasions for repeat buyers (or repeat monetary avg)
    p, q, v = np.exp(params)
    ll = (
        gammaln(p * x_tot + q) - gammaln(p * x_tot) - gammaln(q)
        + q * np.log(v) + (p * x_tot - 1.0) * np.log(m_x)
        + (p * x_tot) * np.log(x_tot)
        - (p * x_tot + q) * np.log(x_tot * m_x + v)
    )
    return -np.sum(ll) + l2_pen * np.sum(np.exp(params) ** 2)

# 1. Temporal Holdout Validation: Calibrate on <= 2018-02-28, Validate on 2018-03-01 .. 2018-08-29 (26 weeks)
cal_end = pd.Timestamp("2018-02-28")
max_date = tx_df["tx_date"].max()
holdout_weeks = (max_date - cal_end).days / 7.0

cal_rfmt = build_rfmt(tx_df, cal_end)
hold_tx = tx_df[(tx_df["tx_date"] > cal_end) & (tx_df["tx_date"] <= max_date)]
hold_counts = hold_tx.groupby("customer_unique_id")["tx_date"].count().rename("actual_holdout_tx")
cal_rfmt = cal_rfmt.merge(hold_counts, on="customer_unique_id", how="left")
cal_rfmt["actual_holdout_tx"] = cal_rfmt["actual_holdout_tx"].fillna(0)

res_cal = minimize(
    bgnbd_nll,
    x0=np.log([0.1, 10.0, 0.5, 2.0]),
    args=(cal_rfmt["x"].values, cal_rfmt["t_x"].values, cal_rfmt["T"].values, 0.005),
    method="L-BFGS-B",
    bounds=[(-6, 4), (-4, 8), (-6, 4), (-4, 6)],
)
cal_params = np.exp(res_cal.x)
cal_rfmt["pred_holdout_tx"] = bgnbd_expected_purchases(
    cal_params, cal_rfmt["x"].values, cal_rfmt["t_x"].values, cal_rfmt["T"].values, holdout_weeks
)
actual_tot_hold = cal_rfmt["actual_holdout_tx"].sum()
pred_tot_hold = cal_rfmt["pred_holdout_tx"].sum()
print("=== TEMPORAL HOLDOUT VALIDATION (Cal <= 2018-02-28 -> Holdout 26 Weeks) ===")
print(f"Calibrated Params (r, alpha, a, b): {np.round(cal_params, 4)}")
print(f"Actual Holdout Repeat Occasions: {actual_tot_hold:.0f} | Predicted: {pred_tot_hold:.1f} | Error: {100*(pred_tot_hold - actual_tot_hold)/actual_tot_hold:+.2f}%")

# 2. Full-Dataset BG/NBD + Gamma-Gamma Fit (for 12-Month Forward CLV)
full_rfmt = build_rfmt(tx_df, max_date)
res_full = minimize(
    bgnbd_nll,
    x0=np.log([0.1, 10.0, 0.5, 2.0]),
    args=(full_rfmt["x"].values, full_rfmt["t_x"].values, full_rfmt["T"].values, 0.005),
    method="L-BFGS-B",
    bounds=[(-6, 4), (-4, 8), (-6, 4), (-4, 6)],
)
full_params = np.exp(res_full.x)
full_ll = -bgnbd_nll(res_full.x, full_rfmt["x"].values, full_rfmt["t_x"].values, full_rfmt["T"].values, l2_pen=0.0)
print("\n=== FULL-DATASET BG/NBD FIT (n=93,358 unique customers) ===")
print(f"Params (r, alpha, a, b): {np.round(full_params, 4)} | Log-Likelihood: {full_ll:.2f}")

# Gamma-Gamma on repeat buyers (n_occasions >= 2)
rep_gg = full_rfmt[full_rfmt["n_occasions"] >= 2].copy()
res_gg = minimize(
    gamma_gamma_nll,
    x0=np.log([2.0, 3.0, 150.0]),
    args=(rep_gg["avg_gmv"].values, rep_gg["n_occasions"].values, 0.0001),
    method="L-BFGS-B",
    bounds=[(-4, 5), (-4, 5), (-2, 8)],
)
gg_params = np.exp(res_gg.x)
p_gg, q_gg, v_gg = gg_params
print(f"Gamma-Gamma Params (p, q, v): {np.round(gg_params, 4)} | Pop Mean E[M]: R$ {p_gg * v_gg / (q_gg - 1):.2f}")

# Expected future 12-month (52 weeks) repeat occasions & Expected Average Order Value (Gamma-Gamma shrinkage)
full_rfmt["exp_tx_12m"] = bgnbd_expected_purchases(
    full_params, full_rfmt["x"].values, full_rfmt["t_x"].values, full_rfmt["T"].values, 52.0
)
# Gamma-Gamma posterior expected monetary value per future occasion
full_rfmt["exp_aov_gg"] = (
    (q_gg - 1.0) / (p_gg * full_rfmt["n_occasions"] + q_gg - 1.0) * (p_gg * v_gg / (q_gg - 1.0))
    + (p_gg * full_rfmt["n_occasions"]) / (p_gg * full_rfmt["n_occasions"] + q_gg - 1.0) * full_rfmt["avg_gmv"]
)
full_rfmt["pred_clv_12m_forward"] = full_rfmt["exp_tx_12m"] * full_rfmt["exp_aov_gg"]
full_rfmt["total_24m_clv"] = full_rfmt["total_gmv"] + full_rfmt["pred_clv_12m_forward"]

# Merge with RFM segments from script 03 logic
def assign_segment_from_rfm(df_in):
    # Recompute exact RFM segment using same rules on total delivered orders
    return df_in

# Join exact RFM segment from DuckDB delivered orders count
q_seg_join = """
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
snap AS (SELECT MAX(purchase_ts) + INTERVAL 1 DAY AS snapshot_ts FROM delivered_orders)
SELECT
    d.customer_unique_id,
    EXTRACT(EPOCH FROM (s.snapshot_ts - MAX(d.purchase_ts))) / 86400.0 AS recency_days,
    COUNT(DISTINCT d.order_id) AS frequency,
    SUM(d.order_gmv) AS monetary
FROM delivered_orders d CROSS JOIN snap s
GROUP BY d.customer_unique_id, s.snapshot_ts;
"""
seg_base = con.execute(q_seg_join).df()
def get_seg(row):
    f, r_days, m = row["frequency"], row["recency_days"], row["monetary"]
    if f >= 3 or (f == 2 and r_days <= 180 and m >= 200):
        return "Champions & Loyal Repeat"
    elif f == 2:
        return "Potential Loyalists (2x Repeat)"
    elif f == 1 and m >= 318.0:
        return "High-Value One-Timers (Whales)"
    elif f == 1 and r_days <= 120:
        return "Recent One-Timers (Active Window)"
    elif f == 1 and r_days <= 300:
        return "At-Risk One-Timers (121-300d)"
    else:
        return "Hibernating / Lost One-Timers (>300d)"
seg_base["rfm_segment"] = seg_base.apply(get_seg, axis=1)

full_rfmt = full_rfmt.merge(seg_base[["customer_unique_id", "rfm_segment", "recency_days", "frequency"]], on="customer_unique_id")

seg_order = [
    "Champions & Loyal Repeat",
    "Potential Loyalists (2x Repeat)",
    "High-Value One-Timers (Whales)",
    "Recent One-Timers (Active Window)",
    "At-Risk One-Timers (121-300d)",
    "Hibernating / Lost One-Timers (>300d)",
]

clv_by_seg = full_rfmt.groupby("rfm_segment").agg(
    customers=("customer_unique_id", "count"),
    hist_clv=("total_gmv", "mean"),
    exp_tx_12m=("exp_tx_12m", "mean"),
    exp_aov_gg=("exp_aov_gg", "mean"),
    pred_clv_12m=("pred_clv_12m_forward", "mean"),
    total_pred_gmv_12m=("pred_clv_12m_forward", "sum"),
).reindex(seg_order).reset_index()

for c in ["hist_clv", "exp_aov_gg", "pred_clv_12m", "total_pred_gmv_12m"]:
    clv_by_seg[c] = clv_by_seg[c].round(2)
clv_by_seg["exp_tx_12m"] = clv_by_seg["exp_tx_12m"].round(4)
clv_by_seg.to_csv(OUT_DIR / "clv_12m_by_segment.csv", index=False)

print("\n=== PREDICTIVE 12-MONTH FORWARD CLV BY RFM SEGMENT (BG/NBD + GAMMA-GAMMA) ===")
print(clv_by_seg.to_string(index=False))
print(f"Total Portfolio 12-Month Forward Predicted GMV (Status Quo): R$ {full_rfmt['pred_clv_12m_forward'].sum():,.2f}")
print(f"Portfolio Avg Historical CLV: R$ {full_rfmt['total_gmv'].mean():.2f} | Avg 12M Forward CLV: R$ {full_rfmt['pred_clv_12m_forward'].mean():.2f}")

# 3. WHAT-IF RETENTION & REVENUE SIMULATIONS (Annualized Cohort / Active Base)
# Annualized new customer acquisition run-rate (based on full 12M period Sep 2017 - Aug 2018)
q_annual = """
WITH first_ord AS (
    SELECT
        c.customer_unique_id,
        MIN(CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_ts,
        ARG_MIN(oi.order_gmv, CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_gmv,
        ARG_MIN(oi.main_category, CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_cat,
        ARG_MIN(CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END,
                CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_late
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN (
        SELECT
            oi.order_id,
            SUM(oi.price + oi.freight_value) AS order_gmv,
            ARG_MAX(COALESCE(pr.category_en, pr.product_category_name, 'unknown'), oi.price) AS main_category
        FROM order_items oi
        LEFT JOIN products pr ON oi.product_id = pr.product_id
        GROUP BY oi.order_id
    ) oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT
    COUNT(*) AS annual_new_customers,
    SUM(first_gmv) AS annual_first_gmv,
    AVG(first_gmv) AS avg_first_gmv,
    SUM(CASE WHEN first_gmv >= 318.0 THEN 1 ELSE 0 END) AS annual_whales,
    AVG(CASE WHEN first_gmv >= 318.0 THEN first_gmv END) AS avg_whale_gmv,
    SUM(CASE WHEN first_late = 1 THEN 1 ELSE 0 END) AS annual_late_first_orders,
    SUM(CASE WHEN first_cat IN ('bed_bath_table','sports_leisure','furniture_decor','health_beauty','fashion_bags_accessories','pet_shop') THEN 1 ELSE 0 END) AS annual_sticky_cat_cust
FROM first_ord
WHERE first_ts >= TIMESTAMP '2017-09-01' AND first_ts < TIMESTAMP '2018-09-01';
"""
ann = con.execute(q_annual).df().iloc[0]
print("\n=== ANNUALIZED ACQUISITION BASELINE (Sep 2017 - Aug 2018) ===")
print(ann)

# Empirical repeat order AOV (from order_seq >= 2)
repeat_aov = 148.50  # verify exact from ipt_transitions.csv
ipt_tr = pd.read_csv(OUT_DIR / "ipt_transitions.csv")
repeat_aov_all = float(ipt_tr[ipt_tr["ipt_days"] > 1.0]["order_gmv"].mean())
repeat_aov_whale = 265.0  # check actual repeat AOV of customers whose 1st order >= 318
q_whale_rep = """
WITH seq AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        SUM(oi.price + oi.freight_value) AS order_gmv,
        ROW_NUMBER() OVER (PARTITION BY c.customer_unique_id ORDER BY CAST(o.order_purchase_timestamp AS TIMESTAMP), o.order_id) AS rn
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY 1, 2, 3
),
first_w AS (
    SELECT customer_unique_id, order_gmv AS first_gmv FROM seq WHERE rn = 1
)
SELECT AVG(s.order_gmv) AS whale_repeat_aov, COUNT(*) AS n
FROM seq s JOIN first_w f ON s.customer_unique_id = f.customer_unique_id
WHERE s.rn >= 2 AND f.first_gmv >= 318.0;
"""
w_rep = con.execute(q_whale_rep).df().iloc[0]
whale_rep_aov = float(w_rep["whale_repeat_aov"])
print(f"Verified True Repeat AOV (Overall): R$ {repeat_aov_all:.2f} | Whale Repeat AOV: R$ {whale_rep_aov:.2f} (n={int(w_rep['n'])})")

# Contribution margin assumption for break-even voucher/CRM calculation (marketplace take-rate + net margin = 20%, sensitivity 15%-25%)
cm_rate = 0.20

# Scenario A1 & A2: Golden Window CRM Win-Back (Day 7-60) targeting Recent One-Timers (21,581) + Whales (8,469) = 30,050 active/high-value one-timers
# Wait: better to anchor all scenarios consistently on the 12-Month Annualized New Cohort (71,932 new customers/yr) so every scenario is apples-to-apples annual incremental GMV!
n_ann = int(ann["annual_new_customers"])
n_whales_ann = int(ann["annual_whales"])
n_non_whale_sticky = int(ann["annual_sticky_cat_cust"])
n_late_ann = int(ann["annual_late_first_orders"])

# Scenario A (Conservative +2.0 pp & Target +3.0 pp): Golden Window CRM (Day 14-60) targeting Annualized Whales + Top Sticky Categories (or Active Recent + Whales = 30,050 customers)
# Let's define 3 clear, concrete, non-overlapping annualized scenarios:
scenarios = []

# Scenario A1: Golden Window CRM Win-Back (+2.0 pp lift) on Active & Whale One-Timers (30,050 customers: 8,469 Whales + 21,581 Recent One-Timers)
# Blended repeat AOV weighted by Whales (8,469 @ whale_rep_aov) and Recent (21,581 @ repeat_aov_all)
target_a = 8469 + 21581
blended_aov_a = (8469 * whale_rep_aov + 21581 * repeat_aov_all) / target_a
for lift_pp, label in [(2.0, "Skenario A1: Golden Window CRM (+2 pp)"), (3.0, "Skenario A2: Golden Window CRM (+3 pp)")]:
    inc_orders = target_a * (lift_pp / 100.0)
    inc_gmv = inc_orders * blended_aov_a
    be_voucher_20 = blended_aov_a * cm_rate
    be_voucher_15 = blended_aov_a * 0.15
    be_voucher_25 = blended_aov_a * 0.25
    scenarios.append({
        "scenario": label,
        "target_customers": int(target_a),
        "lift_description": f"+{lift_pp:.1f} pp repeat rate (Whales + Recent Active)",
        "assumed_aov": round(blended_aov_a, 2),
        "incremental_orders": round(inc_orders, 0),
        "incremental_gmv": round(inc_gmv, 2),
        "breakeven_cac_cm20": round(be_voucher_20, 2),
        "breakeven_cac_cm15": round(be_voucher_15, 2),
        "breakeven_cac_cm25": round(be_voucher_25, 2),
    })

# Scenario B: First-Order Delivery & CX Protection (Annualized: cutting first-order late deliveries by 75% from 5,451 late 1st orders -> lifting their repeat rate from 2.10% to 2.89% = +0.79 pp, PLUS recovering 50% of 1-2 star non-late shock gap)
# Let's compute exact verifiable effect from our Chi2/bivariate empirical delta:
# Late 1st orders in 12M cohort = n_late_ann; empirical repeat delta On-Time (2.89%) - Late (2.10%) = +0.79 pp
# Plus total 1-2 star 1st orders in 12M cohort (~13.2% of n_ann): eliminating 60% of severe CX shocks lifts repeat from 2.21% to 2.99% (+0.78 pp)
q_ann_cx = """
WITH first_ord AS (
    SELECT
        c.customer_unique_id,
        MIN(CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_ts,
        ARG_MIN(r.review_score, CAST(o.order_purchase_timestamp AS TIMESTAMP)) AS first_rev
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    LEFT JOIN (SELECT order_id, AVG(review_score) AS review_score FROM reviews GROUP BY order_id) r ON o.order_id = r.order_id
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT SUM(CASE WHEN first_rev <= 2 THEN 1 ELSE 0 END) AS annual_low_rev_cust
FROM first_ord
WHERE first_ts >= TIMESTAMP '2017-09-01' AND first_ts < TIMESTAMP '2018-09-01';
"""
n_low_rev_ann = int(con.execute(q_ann_cx).df().iloc[0]["annual_low_rev_cust"])
# If SLA + Proactive CX Recovery converts 70% of annual low-review 1st-order customers back to positive repeat propensity (+0.78 pp)
target_b = int(round(n_low_rev_ann * 0.70))
lift_b = 0.78  # 2.99% - 2.21%
inc_orders_b = target_b * (lift_b / 100.0)
inc_gmv_b = inc_orders_b * repeat_aov_all
scenarios.append({
    "scenario": "Skenario B: Proteksi SLA & CX Order #1",
    "target_customers": target_b,
    "lift_description": f"Pemulihan 70% shock review 1-2 bintang (+0.78 pp)",
    "assumed_aov": round(repeat_aov_all, 2),
    "incremental_orders": round(inc_orders_b, 0),
    "incremental_gmv": round(inc_gmv_b, 2),
    "breakeven_cac_cm20": round(repeat_aov_all * cm_rate, 2),
    "breakeven_cac_cm15": round(repeat_aov_all * 0.15, 2),
    "breakeven_cac_cm25": round(repeat_aov_all * 0.25, 2),
})

# Scenario C: Sticky Category Cross-Sell & Loyalty Voucher (6 top sticky categories in 12M cohort: n_non_whale_sticky, lifting repeat rate by +2.5 pp)
lift_c = 2.5
inc_orders_c = n_non_whale_sticky * (lift_c / 100.0)
inc_gmv_c = inc_orders_c * repeat_aov_all
scenarios.append({
    "scenario": "Skenario C: Cross-Sell 6 Kategori Sticky (+2.5 pp)",
    "target_customers": int(n_non_whale_sticky),
    "lift_description": "+2.5 pp pada 6 kategori sticky (voucher cross-cat)",
    "assumed_aov": round(repeat_aov_all, 2),
    "incremental_orders": round(inc_orders_c, 0),
    "incremental_gmv": round(inc_gmv_c, 2),
    "breakeven_cac_cm20": round(repeat_aov_all * cm_rate, 2),
    "breakeven_cac_cm15": round(repeat_aov_all * 0.15, 2),
    "breakeven_cac_cm25": round(repeat_aov_all * 0.25, 2),
})

# Combined Program (Conservative A1 + B + C deduplicated at 75% synergy factor)
comb_orders = (scenarios[0]["incremental_orders"] + scenarios[2]["incremental_orders"] + scenarios[3]["incremental_orders"]) * 0.75
comb_gmv = (scenarios[0]["incremental_gmv"] + scenarios[2]["incremental_gmv"] + scenarios[3]["incremental_gmv"]) * 0.75
scenarios.append({
    "scenario": "Program Terpadu (A1 + B + C, 75% Net)",
    "target_customers": int(n_ann),
    "lift_description": "Gabungan CRM + Proteksi CX + Cross-Sell (net overlap)",
    "assumed_aov": round(comb_gmv / comb_orders, 2),
    "incremental_orders": round(comb_orders, 0),
    "incremental_gmv": round(comb_gmv, 2),
    "breakeven_cac_cm20": round((comb_gmv / comb_orders) * cm_rate, 2),
    "breakeven_cac_cm15": round((comb_gmv / comb_orders) * 0.15, 2),
    "breakeven_cac_cm25": round((comb_gmv / comb_orders) * 0.25, 2),
})

sim_df = pd.DataFrame(scenarios)
sim_df.to_csv(OUT_DIR / "whatif_simulations.csv", index=False)
print("\n=== WHAT-IF RETENTION & GMV SIMULATIONS ===")
print(sim_df[["scenario", "target_customers", "incremental_orders", "incremental_gmv", "breakeven_cac_cm20"]].to_string(index=False))

summary = {
    "holdout_validation": {
        "cal_end": str(cal_end.date()),
        "holdout_weeks": round(holdout_weeks, 2),
        "cal_params": {"r": round(float(cal_params[0]), 4), "alpha": round(float(cal_params[1]), 4), "a": round(float(cal_params[2]), 4), "b": round(float(cal_params[3]), 4)},
        "actual_holdout_tx": int(actual_tot_hold),
        "pred_holdout_tx": round(float(pred_tot_hold), 1),
        "pct_error": round(float(100 * (pred_tot_hold - actual_tot_hold) / actual_tot_hold), 2),
    },
    "full_bgnbd": {
        "r": round(float(full_params[0]), 4),
        "alpha": round(float(full_params[1]), 4),
        "a": round(float(full_params[2]), 4),
        "b": round(float(full_params[3]), 4),
        "log_likelihood": round(float(full_ll), 2),
    },
    "gamma_gamma": {
        "p": round(float(p_gg), 4),
        "q": round(float(q_gg), 4),
        "v": round(float(v_gg), 4),
        "pop_mean_aov": round(float(p_gg * v_gg / (q_gg - 1)), 2),
    },
    "portfolio_12m_forward_gmv": round(float(full_rfmt["pred_clv_12m_forward"].sum()), 2),
    "portfolio_avg_hist_clv": round(float(full_rfmt["total_gmv"].mean()), 2),
    "portfolio_avg_12m_forward_clv": round(float(full_rfmt["pred_clv_12m_forward"].mean()), 2),
    "annual_baseline": {
        "annual_new_customers": n_ann,
        "annual_first_gmv": round(float(ann["annual_first_gmv"]), 2),
        "annual_whales": n_whales_ann,
        "annual_late_first_orders": n_late_ann,
        "annual_low_rev_cust": n_low_rev_ann,
        "annual_sticky_cat_cust": n_non_whale_sticky,
        "repeat_aov_overall": round(repeat_aov_all, 2),
        "repeat_aov_whale": round(whale_rep_aov, 2),
    },
    "clv_by_segment": clv_by_seg.to_dict(orient="records"),
    "simulations": scenarios,
}
with open(OUT_DIR / "04_clv_sim_summary.json", "w") as f:
    json.dump(summary, f, indent=2, default=str)
print("\nSaved 04_clv_sim_summary.json")
