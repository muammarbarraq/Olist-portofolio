import json
import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# Pull clean delivered orders with review score and controls
sql = """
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
"""
df = con.execute(sql).df()
print(f"Modeling dataset rows (clean delivered with review): {len(df):,}")

# Verify 1 review per order
print(f"Unique order_ids: {df['order_id'].nunique():,}")

# Fine-grained delay buckets
# Note: delay_days <= 0 is On-Time/Early; delay_days > 0 is Late
def assign_bucket(d):
    if d <= -10:
        return "01_Early >10d"
    elif d <= -4:
        return "02_Early 4-10d"
    elif d < -1:
        return "03_Early 1-3d"
    elif d <= 0:
        return "04_On-Time (0d)"
    elif d <= 2:
        return "05_Late 1-2d"
    elif d <= 5:
        return "06_Late 3-5d"
    elif d <= 10:
        return "07_Late 6-10d"
    elif d <= 20:
        return "08_Late 11-20d"
    else:
        return "09_Late >20d"

df["delay_bucket"] = df["delay_days"].apply(assign_bucket)
bucket_stats = (
    df.groupby("delay_bucket")
    .agg(
        orders=("order_id", "count"),
        avg_review=("review_score", "mean"),
        pct_1star=("is_1star", lambda x: 100.0 * x.mean()),
        pct_5star=("is_5star", lambda x: 100.0 * x.mean()),
        med_actual_lead=("actual_lead_d", "median"),
    )
    .reset_index()
)
bucket_stats["share_pct"] = 100.0 * bucket_stats["orders"] / len(df)
print("\n=== DELAY BUCKETS (RAW) ===")
print(bucket_stats.to_string(index=False))

# Prepare controls
df["log_price"] = np.log1p(df["total_price"].clip(lower=0))
df["freight_ratio_cap"] = df["freight_ratio"].clip(upper=2.0).fillna(0)
# Group rare categories into 'other' (keep top 15 categories)
top_cats = df["category_en"].value_counts().head(15).index.tolist()
df["cat_grp"] = np.where(df["category_en"].isin(top_cats), df["category_en"], "other")
# Cap extreme delay_pos_days at 45d for linear slope stability (also check uncapped)
df["delay_pos_cap"] = df["delay_pos_days"].clip(upper=45.0)
df["actual_lead_cap"] = df["actual_lead_d"].clip(upper=60.0)

# MODEL 1A: OLS with HC3 robust SEs — Cliff (is_late) + Marginal Slope (delay_pos_cap)
# Controlling for actual_lead_cap, log_price, freight_ratio_cap, item_count, customer_state, cat_grp
formula_1a = (
    "review_score ~ is_late + delay_pos_cap + actual_lead_cap + "
    "log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)"
)
m1a = smf.ols(formula_1a, data=df).fit(cov_type="HC3")
print("\n=== MODEL 1A: OLS REVIEW SCORE (CLIFF + SLOPE + ACTUAL LEAD) ===")
for var in ["Intercept", "is_late", "delay_pos_cap", "actual_lead_cap", "log_price", "freight_ratio_cap", "item_count"]:
    print(f"  {var:20s}: coef={m1a.params[var]:+.4f}, se={m1a.bse[var]:.4f}, t={m1a.tvalues[var]:+.2f}, p={m1a.pvalues[var]:.2e}")
print(f"  R-squared = {m1a.rsquared:.4f}, Adj R2 = {m1a.rsquared_adj:.4f}, N = {int(m1a.nobs):,}")

# MODEL 1B: Horse-race Standardized Betas (Actual Lead Time vs Delay vs Estimate)
# Standardize continuous predictors so we can compare relative importance directly
df_std = df.copy()
for col in ["actual_lead_cap", "delay_days", "promised_lead_d"]:
    df_std[col + "_z"] = (df_std[col] - df_std[col].mean()) / df_std[col].std()
df_std["delay_pos_z"] = (df_std["delay_pos_cap"] - df_std["delay_pos_cap"].mean()) / df_std["delay_pos_cap"].std()

# Sub-test: On-Time orders ONLY — does arriving faster (shorter actual_lead_d) still matter even when On-Time?
df_ontime = df[df["is_late"] == 0].copy()
m_ontime = smf.ols(
    "review_score ~ actual_lead_cap + delay_days + log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)",
    data=df_ontime
).fit(cov_type="HC3")
print("\n=== ON-TIME ONLY SUBSAMPLE: ACTUAL LEAD TIME vs PROMISE BUFFER ===")
for var in ["actual_lead_cap", "delay_days"]:
    print(f"  {var:20s}: coef={m_ontime.params[var]:+.4f}, se={m_ontime.bse[var]:.4f}, p={m_ontime.pvalues[var]:.2e}")

# Standardized full-sample horse race: actual_lead_cap_z vs delay_pos_z + is_late
m1b_std = smf.ols(
    "review_score ~ is_late + delay_pos_z + actual_lead_cap_z + log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)",
    data=df_std
).fit(cov_type="HC3")
print("\n=== MODEL 1B: STANDARDIZED HORSE-RACE (ACTUAL LEAD vs DELAY) ===")
for var in ["is_late", "delay_pos_z", "actual_lead_cap_z"]:
    print(f"  {var:20s}: coef={m1b_std.params[var]:+.4f}, se={m1b_std.bse[var]:.4f}, t={m1b_std.tvalues[var]:+.2f}")

# MODEL 1C: Non-linear Delay Buckets with Full Controls (Reference = 04_On-Time (0d))
formula_1c = (
    "review_score ~ C(delay_bucket, Treatment(reference='04_On-Time (0d)')) + "
    "log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)"
)
m1c = smf.ols(formula_1c, data=df).fit(cov_type="HC3")
bucket_effects = []
ref_mean = df.loc[df["delay_bucket"] == "04_On-Time (0d)", "review_score"].mean()
for b in sorted(df["delay_bucket"].unique()):
    if b == "04_On-Time (0d)":
        bucket_effects.append({"delay_bucket": b, "coef_vs_ontime": 0.0, "se": 0.0, "adj_score": ref_mean})
    else:
        key = f"C(delay_bucket, Treatment(reference='04_On-Time (0d)'))[T.{b}]"
        c = float(m1c.params[key])
        se = float(m1c.bse[key])
        bucket_effects.append({"delay_bucket": b, "coef_vs_ontime": round(c, 4), "se": round(se, 4), "adj_score": round(ref_mean + c, 4)})
bucket_eff_df = pd.DataFrame(bucket_effects)
print("\n=== MODEL 1C: CONTROLLED BUCKET EFFECTS (vs On-Time 0d) ===")
print(bucket_eff_df.to_string(index=False))

# MODEL 2: Logistic Regression for 1-Star Review Probability
# Keep clean controls (state + category + price + freight + item_count)
formula_logit = (
    "is_1star ~ is_late + delay_pos_cap + actual_lead_cap + "
    "log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)"
)
m2 = smf.logit(formula_logit, data=df).fit(disp=False, maxiter=100)
m2_mfx = m2.get_margeff(at="overall")
mfx_df = m2_mfx.summary_frame()
print("\n=== MODEL 2: LOGISTIC REGRESSION (1-STAR PROBABILITY) ===")
for var in ["is_late", "delay_pos_cap", "actual_lead_cap", "log_price", "freight_ratio_cap", "item_count"]:
    coef = m2.params[var]
    or_val = np.exp(coef)
    ame = mfx_df.loc[var, "dy/dx"]
    pval = m2.pvalues[var]
    print(f"  {var:20s}: logit={coef:+.4f}, OR={or_val:.3f}, AME={ame*100:+.2f} pp, p={pval:.2e}")
print(f"  Pseudo R2 = {m2.prsquared:.4f}")

# Simple binary model (without splitting delay_pos_cap) to get TOTAL average causal effect of Late vs On-Time
m_bin_ols = smf.ols(
    "review_score ~ is_late + log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)",
    data=df
).fit(cov_type="HC3")
m_bin_logit = smf.logit(
    "is_1star ~ is_late + log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)",
    data=df
).fit(disp=False, maxiter=100)
m_bin_mfx = m_bin_logit.get_margeff(at="overall").summary_frame()
print("\n=== TOTAL AVERAGE CAUSAL EFFECT (LATE vs ON-TIME, CONTROLLED) ===")
print(f"  OLS is_late (Review Score): {m_bin_ols.params['is_late']:+.4f} stars (SE={m_bin_ols.bse['is_late']:.4f}, p={m_bin_ols.pvalues['is_late']:.2e})")
print(f"  Logit is_late (1-Star):     OR={np.exp(m_bin_logit.params['is_late']):.2f}x, AME={m_bin_mfx.loc['is_late','dy/dx']*100:+.2f} pp")

# Stratified Exact Matching Check (State x Category x Price Quartile)
df["price_q"] = pd.qcut(df["total_price"], 4, labels=["Q1", "Q2", "Q3", "Q4"])
df["stratum"] = df["customer_state"] + "|" + df["cat_grp"] + "|" + df["price_q"].astype(str)
grp = df.groupby(["stratum", "is_late"]).agg(
    n=("review_score", "count"),
    mean_rev=("review_score", "mean"),
    mean_1s=("is_1star", "mean"),
).unstack()
valid = grp.dropna()
# Weight by treated (is_late == 1) count (ATT: Average Treatment Effect on the Treated)
w = valid[("n", 1)]
att_rev = np.average(valid[("mean_rev", 1)] - valid[("mean_rev", 0)], weights=w)
att_1s = np.average(valid[("mean_1s", 1)] - valid[("mean_1s", 0)], weights=w)
print("\n=== STRATIFIED EXACT MATCHING ROBUSTNESS CHECK (ATT) ===")
print(f"  Matched strata: {len(valid):,} (covering {int(w.sum()):,} of {int(df['is_late'].sum()):,} late orders)")
print(f"  ATT Review Score: {att_rev:+.4f} stars")
print(f"  ATT 1-Star Rate:  {att_1s*100:+.2f} pp")

# Save results
res = {
    "n_obs": int(len(df)),
    "national_avg_review": round(float(df["review_score"].mean()), 4),
    "national_1star_pct": round(float(100.0 * df["is_1star"].mean()), 2),
    "ontime_avg_review": round(float(df.loc[df["is_late"]==0, "review_score"].mean()), 4),
    "late_avg_review": round(float(df.loc[df["is_late"]==1, "review_score"].mean()), 4),
    "ontime_1star_pct": round(float(100.0 * df.loc[df["is_late"]==0, "is_1star"].mean()), 2),
    "late_1star_pct": round(float(100.0 * df.loc[df["is_late"]==1, "is_1star"].mean()), 2),
    "buckets_raw": bucket_stats.to_dict(orient="records"),
    "buckets_controlled": bucket_eff_df.to_dict(orient="records"),
    "model_1a_ols": {
        "r2": round(float(m1a.rsquared), 4),
        "adj_r2": round(float(m1a.rsquared_adj), 4),
        "coefs": {
            v: {
                "coef": round(float(m1a.params[v]), 4),
                "se": round(float(m1a.bse[v]), 4),
                "t": round(float(m1a.tvalues[v]), 2),
                "p": float(m1a.pvalues[v]),
            }
            for v in ["Intercept", "is_late", "delay_pos_cap", "actual_lead_cap", "log_price", "freight_ratio_cap", "item_count"]
        },
    },
    "model_1b_std": {
        v: {"coef": round(float(m1b_std.params[v]), 4), "se": round(float(m1b_std.bse[v]), 4)}
        for v in ["is_late", "delay_pos_z", "actual_lead_cap_z"]
    },
    "ontime_only_actual_vs_buffer": {
        v: {"coef": round(float(m_ontime.params[v]), 4), "se": round(float(m_ontime.bse[v]), 4), "p": float(m_ontime.pvalues[v])}
        for v in ["actual_lead_cap", "delay_days"]
    },
    "model_2_logit": {
        "pseudo_r2": round(float(m2.prsquared), 4),
        "coefs": {
            v: {
                "logit": round(float(m2.params[v]), 4),
                "odds_ratio": round(float(np.exp(m2.params[v])), 3),
                "ame_pp": round(float(mfx_df.loc[v, "dy/dx"] * 100), 2),
                "p": float(m2.pvalues[v]),
            }
            for v in ["is_late", "delay_pos_cap", "actual_lead_cap", "log_price", "freight_ratio_cap", "item_count"]
        },
    },
    "total_ate_controlled": {
        "ols_is_late_stars": round(float(m_bin_ols.params["is_late"]), 4),
        "ols_se": round(float(m_bin_ols.bse["is_late"]), 4),
        "logit_or": round(float(np.exp(m_bin_logit.params["is_late"])), 2),
        "logit_ame_pp": round(float(m_bin_mfx.loc["is_late", "dy/dx"] * 100), 2),
    },
    "stratified_matching_att": {
        "matched_strata": int(len(valid)),
        "matched_late_orders": int(w.sum()),
        "att_review_stars": round(float(att_rev), 4),
        "att_1star_pp": round(float(att_1s * 100), 2),
    },
}
with open(OUT_DIR / "03_causal_results.json", "w") as f:
    json.dump(res, f, indent=2)
print("\nSaved 03_causal_results.json")
