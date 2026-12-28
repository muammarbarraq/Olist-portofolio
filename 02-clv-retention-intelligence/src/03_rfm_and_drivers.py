import json
import os
import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import chi2_contingency
from sklearn.metrics import roc_auc_score


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. RFM Customer Master Table (Delivered Orders)
q_rfm_base = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        c.customer_state,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        CAST(o.order_delivered_customer_date AS TIMESTAMP) AS delivered_ts,
        CAST(o.order_estimated_delivery_date AS TIMESTAMP) AS est_ts,
        CASE
            WHEN o.order_delivered_customer_date IS NOT NULL
             AND o.order_estimated_delivery_date IS NOT NULL
             AND CAST(o.order_delivered_customer_date AS TIMESTAMP) > CAST(o.order_estimated_delivery_date AS TIMESTAMP)
            THEN 1 ELSE 0
        END AS is_late,
        oi.order_gmv,
        oi.item_gmv,
        oi.main_category,
        r.review_score,
        p.main_payment_type,
        p.max_installments
    FROM orders o
    JOIN customers c ON o.customer_id = c.customer_id
    JOIN (
        SELECT
            oi.order_id,
            SUM(oi.price + oi.freight_value) AS order_gmv,
            SUM(oi.price) AS item_gmv,
            ARG_MAX(COALESCE(pr.category_en, pr.product_category_name, 'unknown'), oi.price) AS main_category
        FROM order_items oi
        LEFT JOIN products pr ON oi.product_id = pr.product_id
        GROUP BY oi.order_id
    ) oi ON o.order_id = oi.order_id
    LEFT JOIN (
        SELECT order_id, AVG(review_score) AS review_score
        FROM reviews
        GROUP BY order_id
    ) r ON o.order_id = r.order_id
    LEFT JOIN (
        SELECT
            order_id,
            ARG_MAX(payment_type, payment_value) AS main_payment_type,
            MAX(payment_installments) AS max_installments
        FROM payments
        GROUP BY order_id
    ) p ON o.order_id = p.order_id
    WHERE o.order_status = 'delivered'
),
snap AS (
    SELECT MAX(purchase_ts) + INTERVAL 1 DAY AS snapshot_ts FROM delivered_orders
),
cust_rfm AS (
    SELECT
        d.customer_unique_id,
        ARG_MIN(d.customer_state, d.purchase_ts) AS first_state,
        MIN(d.purchase_ts) AS first_purchase_ts,
        MAX(d.purchase_ts) AS last_purchase_ts,
        EXTRACT(EPOCH FROM (s.snapshot_ts - MAX(d.purchase_ts))) / 86400.0 AS recency_days,
        COUNT(DISTINCT d.order_id) AS frequency,
        SUM(d.order_gmv) AS monetary,
        AVG(d.order_gmv) AS aov,
        AVG(d.review_score) AS avg_review_score,
        AVG(d.is_late) AS late_rate,
        ARG_MIN(d.main_category, d.purchase_ts) AS first_category,
        ARG_MAX(d.main_category, d.order_gmv) AS top_category,
        ARG_MIN(d.order_gmv, d.purchase_ts) AS first_order_gmv,
        ARG_MIN(d.review_score, d.purchase_ts) AS first_review_score,
        ARG_MIN(d.is_late, d.purchase_ts) AS first_is_late,
        ARG_MIN(d.main_payment_type, d.purchase_ts) AS first_payment_type,
        ARG_MIN(d.max_installments, d.purchase_ts) AS first_installments,
        EXTRACT(EPOCH FROM (MAX(d.purchase_ts) - MIN(d.purchase_ts))) / 86400.0 AS lifespan_days
    FROM delivered_orders d
    CROSS JOIN snap s
    GROUP BY d.customer_unique_id, s.snapshot_ts
)
SELECT
    *,
    NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
    CASE
        WHEN frequency = 1 THEN 1
        WHEN frequency = 2 THEN 3
        ELSE 5
    END AS f_score,
    NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
FROM cust_rfm;
"""
rfm_df = con.execute(q_rfm_base).df()
print(f"RFM Master rows: {len(rfm_df)}, Snapshot Recency min={rfm_df['recency_days'].min():.1f}d, max={rfm_df['recency_days'].max():.1f}d")

# Business-meaningful mutually exclusive RFM segments tailored to Olist's 97% F=1 structure
def assign_segment(row):
    f = row["frequency"]
    r_days = row["recency_days"]
    m = row["monetary"]
    # Monetary cutoffs based on quantiles: P80 (~208.5), P50 (~107.8)
    if f >= 3 or (f == 2 and r_days <= 180 and m >= 200):
        return "Champions & Loyal Repeat"
    elif f == 2:
        return "Potential Loyalists (2x Repeat)"
    elif f == 1 and m >= 318.0:  # Top 10% monetary whales
        return "High-Value One-Timers (Whales)"
    elif f == 1 and r_days <= 120:
        return "Recent One-Timers (Active Window)"
    elif f == 1 and r_days <= 300:
        return "At-Risk One-Timers (121-300d)"
    else:
        return "Hibernating / Lost One-Timers (>300d)"

rfm_df["rfm_segment"] = rfm_df.apply(assign_segment, axis=1)

seg_order = [
    "Champions & Loyal Repeat",
    "Potential Loyalists (2x Repeat)",
    "High-Value One-Timers (Whales)",
    "Recent One-Timers (Active Window)",
    "At-Risk One-Timers (121-300d)",
    "Hibernating / Lost One-Timers (>300d)",
]

seg_profile = rfm_df.groupby("rfm_segment").agg(
    customers=("customer_unique_id", "count"),
    total_gmv=("monetary", "sum"),
    avg_clv=("monetary", "mean"),
    median_clv=("monetary", "median"),
    avg_aov=("aov", "mean"),
    avg_recency_days=("recency_days", "mean"),
    avg_freq=("frequency", "mean"),
    avg_review=("avg_review_score", "mean"),
    late_rate_pct=("late_rate", lambda x: 100.0 * x.mean()),
    top_cat=("top_category", lambda x: x.value_counts().index[0]),
).reindex(seg_order).reset_index()

seg_profile["cust_pct"] = (100.0 * seg_profile["customers"] / seg_profile["customers"].sum()).round(2)
seg_profile["gmv_pct"] = (100.0 * seg_profile["total_gmv"] / seg_profile["total_gmv"].sum()).round(2)
for col in ["total_gmv", "avg_clv", "median_clv", "avg_aov", "avg_recency_days", "avg_freq", "avg_review", "late_rate_pct"]:
    seg_profile[col] = seg_profile[col].round(2)

seg_profile.to_csv(OUT_DIR / "rfm_segments.csv", index=False)
print("\n=== RFM SEGMENT PROFILES ===")
print(seg_profile[["rfm_segment", "customers", "cust_pct", "gmv_pct", "avg_clv", "avg_aov", "avg_review", "late_rate_pct", "top_cat"]].to_string(index=False))

# 2. Right-Censored Repeat Purchase Drivers Analysis (>=180 days observation window)
# Max purchase date is 2018-08-29 -> cutoff first_purchase_ts <= 2018-03-02
max_ts = rfm_df["last_purchase_ts"].max()
cutoff_ts = max_ts - pd.Timedelta(days=180)
print(f"\nRight-censoring cutoff: first_purchase_ts <= {cutoff_ts} (180d observation window)")

# Check whether customer placed a TRUE repeat order (>24h after 1st order) within 180 days (or overall)
q_rc_orders = """
WITH delivered_orders AS (
    SELECT
        c.customer_unique_id,
        o.order_id,
        CAST(o.order_purchase_timestamp AS TIMESTAMP) AS purchase_ts,
        oi.main_category,
        oi.order_gmv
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
),
seq AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS rn,
        MIN(purchase_ts) OVER (PARTITION BY customer_unique_id) AS first_ts,
        ARG_MIN(main_category, purchase_ts) OVER (PARTITION BY customer_unique_id) AS first_cat
    FROM delivered_orders
)
SELECT
    customer_unique_id,
    MAX(CASE WHEN rn >= 2 THEN 1 ELSE 0 END) AS has_any_repeat,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24 THEN 1 ELSE 0 END) AS has_true_repeat_gt24h,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 86400.0 <= 180 THEN 1 ELSE 0 END) AS has_true_repeat_180d,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND main_category = first_cat THEN 1 ELSE 0 END) AS has_same_cat_repeat,
    MAX(CASE WHEN rn >= 2 AND EXTRACT(EPOCH FROM (purchase_ts - first_ts)) / 3600.0 > 24
              AND main_category <> first_cat THEN 1 ELSE 0 END) AS has_cross_cat_repeat
FROM seq
GROUP BY customer_unique_id;
"""
rc_flags = con.execute(q_rc_orders).df()
rfm_full = rfm_df.merge(rc_flags, on="customer_unique_id", how="left")
elig = rfm_full[rfm_full["first_purchase_ts"] <= cutoff_ts].copy()
print(f"Eligible right-censored customers (>=180d window): {len(elig):,}")
print(f"  Raw repeat rate (eligible): {100*elig['has_any_repeat'].mean():.2f}%")
print(f"  True repeat >24h overall (eligible): {100*elig['has_true_repeat_gt24h'].mean():.2f}%")
print(f"  True repeat >24h within 180d (equal window): {100*elig['has_true_repeat_180d'].mean():.2f}%")

# 2A. Category Stickiness (Top categories with >= 500 eligible customers)
cat_stats = elig.groupby("first_category").agg(
    eligible_cust=("customer_unique_id", "count"),
    any_repeat=("has_any_repeat", "sum"),
    true_repeat_gt24h=("has_true_repeat_gt24h", "sum"),
    true_repeat_180d=("has_true_repeat_180d", "sum"),
    same_cat_repeat=("has_same_cat_repeat", "sum"),
    cross_cat_repeat=("has_cross_cat_repeat", "sum"),
    avg_first_gmv=("first_order_gmv", "mean"),
    avg_first_review=("first_review_score", "mean"),
    first_late_pct=("first_is_late", lambda x: 100.0 * x.mean()),
).reset_index()

cat_stats = cat_stats[cat_stats["eligible_cust"] >= 500].copy()
cat_stats["raw_repeat_pct"] = (100.0 * cat_stats["any_repeat"] / cat_stats["eligible_cust"]).round(2)
cat_stats["true_repeat_gt24h_pct"] = (100.0 * cat_stats["true_repeat_gt24h"] / cat_stats["eligible_cust"]).round(2)
cat_stats["true_repeat_180d_pct"] = (100.0 * cat_stats["true_repeat_180d"] / cat_stats["eligible_cust"]).round(2)
cat_stats["same_cat_share_pct"] = (100.0 * cat_stats["same_cat_repeat"] / cat_stats["true_repeat_gt24h"].replace(0, np.nan)).round(1)
cat_stats["cross_cat_share_pct"] = (100.0 * cat_stats["cross_cat_repeat"] / cat_stats["true_repeat_gt24h"].replace(0, np.nan)).round(1)
cat_stats["avg_first_gmv"] = cat_stats["avg_first_gmv"].round(2)
cat_stats["avg_first_review"] = cat_stats["avg_first_review"].round(2)
cat_stats["first_late_pct"] = cat_stats["first_late_pct"].round(2)
cat_stats = cat_stats.sort_values("true_repeat_gt24h_pct", ascending=False)
cat_stats.to_csv(OUT_DIR / "category_stickiness.csv", index=False)
print("\n=== TOP 15 STICKY CATEGORIES (Eligible >=180d Window, n>=500) ===")
print(cat_stats.head(15)[["first_category", "eligible_cust", "raw_repeat_pct", "true_repeat_gt24h_pct", "true_repeat_180d_pct", "same_cat_share_pct", "avg_first_gmv"]].to_string(index=False))

# Overall same-cat vs cross-cat split among all eligible true repeaters
tot_true_rep = int(elig["has_true_repeat_gt24h"].sum())
same_cat_tot = int(elig["has_same_cat_repeat"].sum())
cross_cat_tot = int(elig["has_cross_cat_repeat"].sum())
print(f"\nOverall True Repeaters (eligible): {tot_true_rep} | Same-Category: {same_cat_tot} ({100*same_cat_tot/tot_true_rep:.1f}%) | Cross-Category: {cross_cat_tot} ({100*cross_cat_tot/tot_true_rep:.1f}%)")

# 2B. First-Order CX & Delivery Effect (Bivariate + Chi-Square)
elig["rev_bucket"] = pd.cut(
    elig["first_review_score"],
    bins=[0, 2.5, 3.5, 5.5],
    labels=["1-2 Bintang (Negatif)", "3 Bintang (Netral)", "4-5 Bintang (Positif)"]
)
cx_rev = elig.dropna(subset=["rev_bucket"]).groupby("rev_bucket", observed=False).agg(
    customers=("customer_unique_id", "count"),
    true_repeat_gt24h_pct=("has_true_repeat_gt24h", lambda x: round(100.0 * x.mean(), 2)),
    true_repeat_180d_pct=("has_true_repeat_180d", lambda x: round(100.0 * x.mean(), 2)),
    raw_repeat_pct=("has_any_repeat", lambda x: round(100.0 * x.mean(), 2)),
).reset_index()
print("\n=== FIRST-ORDER REVIEW SCORE VS REPEAT RATE ===")
print(cx_rev.to_string(index=False))

cx_late = elig.groupby("first_is_late").agg(
    customers=("customer_unique_id", "count"),
    true_repeat_gt24h_pct=("has_true_repeat_gt24h", lambda x: round(100.0 * x.mean(), 2)),
    true_repeat_180d_pct=("has_true_repeat_180d", lambda x: round(100.0 * x.mean(), 2)),
    raw_repeat_pct=("has_any_repeat", lambda x: round(100.0 * x.mean(), 2)),
).reset_index()
cx_late["status"] = cx_late["first_is_late"].map({0: "Tepat Waktu (On-Time)", 1: "Terlambat (Late)"})
print("\n=== FIRST-ORDER DELIVERY TIMELINESS VS REPEAT RATE ===")
print(cx_late[["status", "customers", "true_repeat_gt24h_pct", "true_repeat_180d_pct", "raw_repeat_pct"]].to_string(index=False))

# Chi-square tests
ct_rev = pd.crosstab(elig["first_review_score"] <= 2, elig["has_true_repeat_gt24h"])
chi2_rev, p_rev, _, _ = chi2_contingency(ct_rev)
ct_late = pd.crosstab(elig["first_is_late"], elig["has_true_repeat_gt24h"])
chi2_late, p_late, _, _ = chi2_contingency(ct_late)
print(f"Chi2 Low Review (1-2 vs 3-5) -> True Repeat: chi2={chi2_rev:.2f}, p={p_rev:.4e}")
print(f"Chi2 Late Delivery (1 vs 0) -> True Repeat: chi2={chi2_late:.2f}, p={p_late:.4e}")

# 2C. Payment Profile
pay_stats = elig.groupby("first_payment_type").agg(
    customers=("customer_unique_id", "count"),
    true_repeat_gt24h_pct=("has_true_repeat_gt24h", lambda x: round(100.0 * x.mean(), 2)),
    true_repeat_180d_pct=("has_true_repeat_180d", lambda x: round(100.0 * x.mean(), 2)),
    avg_first_gmv=("first_order_gmv", lambda x: round(x.mean(), 2)),
    avg_installments=("first_installments", lambda x: round(x.mean(), 2)),
).reset_index().sort_values("customers", ascending=False)
pay_stats.to_csv(OUT_DIR / "payment_repeat.csv", index=False)
print("\n=== FIRST-ORDER PAYMENT TYPE VS REPEAT RATE ===")
print(pay_stats.to_string(index=False))

# 2D. Multivariate Logistic Regression (Predicting True Repeat >24h on >=180d Eligible Cohort)
mod_df = elig.dropna(subset=["first_review_score", "first_order_gmv", "first_payment_type", "first_state"]).copy()
mod_df["low_review_1_2"] = (mod_df["first_review_score"] <= 2).astype(int)
mod_df["mid_review_3"] = ((mod_df["first_review_score"] > 2) & (mod_df["first_review_score"] <= 3.5)).astype(int)
mod_df["log_first_gmv"] = np.log1p(mod_df["first_order_gmv"])
mod_df["is_sp"] = (mod_df["first_state"] == "SP").astype(int)
mod_df["is_boleto"] = (mod_df["first_payment_type"] == "boleto").astype(int)
mod_df["is_voucher"] = (mod_df["first_payment_type"] == "voucher").astype(int)
mod_df["cat_bed_bath"] = (mod_df["first_category"] == "bed_bath_table").astype(int)
mod_df["cat_sports"] = (mod_df["first_category"] == "sports_leisure").astype(int)
mod_df["cat_furniture"] = (mod_df["first_category"] == "furniture_decor").astype(int)
mod_df["cat_health"] = (mod_df["first_category"] == "health_beauty").astype(int)
mod_df["cat_fashion_bags"] = (mod_df["first_category"] == "fashion_bags_accessories").astype(int)
mod_df["cat_pet_shop"] = (mod_df["first_category"] == "pet_shop").astype(int)

features = [
    "low_review_1_2",
    "mid_review_3",
    "first_is_late",
    "log_first_gmv",
    "is_sp",
    "is_boleto",
    "is_voucher",
    "cat_bed_bath",
    "cat_sports",
    "cat_furniture",
    "cat_health",
    "cat_fashion_bags",
    "cat_pet_shop",
]
X = sm.add_constant(mod_df[features])
y = mod_df["has_true_repeat_gt24h"].astype(int)
logit_mod = sm.Logit(y, X).fit(disp=False)
pred_prob = logit_mod.predict(X)
auc = roc_auc_score(y, pred_prob)

or_df = pd.DataFrame({
    "feature": logit_mod.params.index,
    "coef": logit_mod.params.values,
    "odds_ratio": np.exp(logit_mod.params.values),
    "ci_low": np.exp(logit_mod.conf_int()[0].values),
    "ci_high": np.exp(logit_mod.conf_int()[1].values),
    "p_value": logit_mod.pvalues.values,
})
or_df.to_csv(OUT_DIR / "logit_odds_ratios.csv", index=False)
print(f"\n=== MULTIVARIATE LOGISTIC REGRESSION (n={len(mod_df):,}, AUC={auc:.4f}, Pseudo-R2={logit_mod.prsquared:.4f}) ===")
print(or_df[or_df["feature"] != "const"].to_string(index=False))

summary = {
    "rfm_segments": seg_profile.to_dict(orient="records"),
    "eligible_n": int(len(elig)),
    "cutoff_date": str(cutoff_ts),
    "eligible_true_repeat_gt24h_pct": round(100.0 * elig["has_true_repeat_gt24h"].mean(), 2),
    "eligible_true_repeat_180d_pct": round(100.0 * elig["has_true_repeat_180d"].mean(), 2),
    "same_cat_share_overall_pct": round(100.0 * same_cat_tot / tot_true_rep, 1),
    "cross_cat_share_overall_pct": round(100.0 * cross_cat_tot / tot_true_rep, 1),
    "cx_review": cx_rev.to_dict(orient="records"),
    "cx_late": cx_late[["status", "customers", "true_repeat_gt24h_pct", "true_repeat_180d_pct", "raw_repeat_pct"]].to_dict(orient="records"),
    "chi2_low_review": {"chi2": round(float(chi2_rev), 2), "p_value": float(p_rev)},
    "chi2_late": {"chi2": round(float(chi2_late), 2), "p_value": float(p_late)},
    "logit_n": int(len(mod_df)),
    "logit_auc": round(float(auc), 4),
    "logit_pseudo_r2": round(float(logit_mod.prsquared), 4),
    "logit_or": or_df.to_dict(orient="records"),
}
with open(OUT_DIR / "03_rfm_drivers_summary.json", "w") as f:
    json.dump(summary, f, indent=2, default=str)
print("\nSaved 03_rfm_drivers_summary.json")
