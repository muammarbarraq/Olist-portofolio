import json
import duckdb
import numpy as np
import pandas as pd


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. Seller Operational SLA Risk Segmentation (SQL CTEs + Window Functions)
seller_sql = """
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
"""
seg_df = con.execute(seller_sql).df()
print("=== SELLER SLA RISK SEGMENTATION ===")
print(seg_df.to_string(index=False))

# Check concentration of breaches among top sellers
top_breach_sql = """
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
"""
top_breach_df = con.execute(top_breach_sql).df()
print("\n=== TOP 15 SELLERS BY SLA BREACH VOLUME ===")
print(top_breach_df.to_string(index=False))

# Check how many sellers account for 50% of all breaches
pareto_df = con.execute("""
WITH primary_item AS (
    SELECT oi.order_id, oi.seller_id,
           ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT order_id, MAX(shipping_limit_date) AS shipping_limit_date FROM order_items GROUP BY 1
),
sa AS (
    SELECT pi.seller_id,
           SUM(CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END) AS breaches
    FROM orders o
    INNER JOIN order_totals ot ON o.order_id = ot.order_id
    INNER JOIN primary_item pi ON o.order_id = pi.order_id AND pi.rn = 1
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at IS NOT NULL AND o.order_delivered_carrier_date IS NOT NULL
      AND o.order_delivered_customer_date IS NOT NULL AND o.order_estimated_delivery_date IS NOT NULL
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
    GROUP BY 1
),
rk AS (
    SELECT seller_id, breaches,
           ROW_NUMBER() OVER (ORDER BY breaches DESC) AS rn,
           COUNT(*) OVER () AS total_sellers,
           100.0 * SUM(breaches) OVER (ORDER BY breaches DESC) / SUM(breaches) OVER () AS cum_pct
    FROM sa
)
SELECT
    MIN(CASE WHEN cum_pct >= 50.0 THEN rn END) AS sellers_for_50pct_breaches,
    MIN(CASE WHEN cum_pct >= 80.0 THEN rn END) AS sellers_for_80pct_breaches,
    MAX(total_sellers) AS total_active_sellers
FROM rk
""").df()
print("\n=== PARETO CONCENTRATION OF BREACHES ===")
print(pareto_df.to_string(index=False))

# ==============================================================================
# 2. WHAT-IF BUSINESS SIMULATION (Python + Order-Level Counterfactual Engine)
# ==============================================================================
# Load order-level clean dataset for exact order-level counterfactual simulation
sim_sql = """
WITH primary_item AS (
    SELECT oi.order_id, oi.seller_id,
           ROW_NUMBER() OVER (PARTITION BY oi.order_id ORDER BY oi.price DESC, oi.order_item_id ASC) AS rn
    FROM order_items oi
),
order_totals AS (
    SELECT order_id, SUM(price) AS total_price, SUM(freight_value) AS total_freight,
           MAX(shipping_limit_date) AS shipping_limit_date
    FROM order_items GROUP BY 1
)
SELECT
    o.order_id,
    pi.seller_id,
    s.seller_state,
    c.customer_state,
    ot.total_price,
    ot.total_freight,
    ot.total_price + ot.total_freight AS gmv,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_purchase_timestamp)) / 86400.0 AS actual_lead_d,
    EXTRACT(EPOCH FROM (o.order_delivered_customer_date - o.order_estimated_delivery_date)) / 86400.0 AS delay_days,
    CASE WHEN o.order_delivered_customer_date > o.order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late,
    CASE WHEN o.order_delivered_carrier_date > ot.shipping_limit_date THEN 1 ELSE 0 END AS is_breach,
    GREATEST(0.0, EXTRACT(EPOCH FROM (o.order_delivered_carrier_date - ot.shipping_limit_date)) / 86400.0) AS breach_excess_d,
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
"""
df = con.execute(sim_sql).df()

# Load our empirical causal parameters from 03_causal_results.json
with open(OUT_DIR / "03_causal_results.json") as f:
    causal = json.load(f)

# Controlled causal effects when an order flips from Late -> On-Time:
# Use exact Stratified Matching / OLS ATE: +1.7127 stars, -39.34 pp 1-star probability (conservative: also note logit AME)
# Actually even more accurate: for each flipped order, we know its exact delay_days!
# Use Model 1A & empirical bucket differences:
# If an order flips from Late (delay_days > 0) to On-Time (delay_days <= 0):
#   Delta Review = +0.9091 (cliff) + 0.0312 * min(delay_days, 45) + 0.0291 * days_saved
#   For orders that stay late but have fewer days late, Delta Review = (0.0312 + 0.0291) * days_saved
# And for 1-star avoidance when flipping Late -> On-Time: use empirical stratified ATT (-0.3934 per flipped late order)!
ATT_REV_PER_FLIP = abs(causal["total_ate_controlled"]["ols_is_late_stars"])  # 1.7127 stars
ATT_1STAR_PER_FLIP = abs(causal["stratified_matching_att"]["att_1star_pp"]) / 100.0  # 0.3934

N_TOT = len(df)
N_REV = df["review_score"].notna().sum()
BASE_LATE = int(df["is_late"].sum())
BASE_LATE_RATE = 100.0 * BASE_LATE / N_TOT
BASE_1STAR = int(df["is_1star"].sum())
BASE_AVG_REV = float(df["review_score"].mean())

# Identify seller risk tiers
seller_stats = df.groupby("seller_id").agg(
    s_orders=("order_id", "count"),
    s_breach_rate=("is_breach", "mean"),
    s_breaches=("is_breach", "sum"),
).reset_index()
df = df.merge(seller_stats, on="seller_id", how="left")

# --- SCENARIO A: Enforce Seller Handoff SLA (<= shipping_limit_date) on High-Risk & Critical Sellers
# (Active sellers >= 10 orders AND breach_rate >= 10%)
target_a = (df["s_orders"] >= 10) & (df["s_breach_rate"] >= 0.10) & (df["is_breach"] == 1)
# If breach_excess_d is eliminated (handed off on shipping_limit_date), new_delay = delay_days - breach_excess_d
# Also compute if ALL sellers enforce SLA (full ceiling) for comparison
flipped_a = target_a & (df["is_late"] == 1) & ((df["delay_days"] - df["breach_excess_d"]) <= 0)
still_late_improved_a = target_a & (df["is_late"] == 1) & ((df["delay_days"] - df["breach_excess_d"]) > 0)

late_red_a = int(flipped_a.sum())
# Review lift from flipped orders + partial days saved on still-late orders (capped at 15d)
days_saved_partial_a = df.loc[still_late_improved_a, "breach_excess_d"].clip(upper=15.0).sum()
rev_points_a = late_red_a * ATT_REV_PER_FLIP + days_saved_partial_a * (0.0312 + 0.0291)
rev_lift_a = rev_points_a / N_REV
avoided_1star_a = int(round(late_red_a * ATT_1STAR_PER_FLIP))
gmv_protected_a = float(df.loc[flipped_a, "gmv"].sum())
n_target_sellers_a = int(df.loc[(df["s_orders"] >= 10) & (df["s_breach_rate"] >= 0.10), "seller_id"].nunique())

# Full SLA enforcement across ALL sellers (sensitivity)
flipped_a_all = (df["is_breach"] == 1) & (df["is_late"] == 1) & ((df["delay_days"] - df["breach_excess_d"]) <= 0)
late_red_a_all = int(flipped_a_all.sum())

# --- SCENARIO B: Regional Fulfillment Hubs / Local Seller Recruitment in Deficit Corridors
# Target: Inter-state orders from Southeast/South ('SP','PR','MG','SC','RS') -> RJ and Northeast ('BA','CE','PE','AL','MA','PB','RN','PI','SE')
NE_STATES = ["BA", "CE", "PE", "AL", "MA", "PB", "RN", "PI", "SE"]
SE_S_ORIGINS = ["SP", "PR", "MG", "SC", "RS"]

# Compute actual intra-state benchmark late rates & freight ratios:
rj_intra_late = df.loc[(df["seller_state"] == "RJ") & (df["customer_state"] == "RJ"), "is_late"].mean()
sp_intra_late = df.loc[(df["seller_state"] == "SP") & (df["customer_state"] == "SP"), "is_late"].mean()
rj_intra_freight_ratio = (
    df.loc[(df["seller_state"] == "RJ") & (df["customer_state"] == "RJ"), "total_freight"].sum() /
    df.loc[(df["seller_state"] == "RJ") & (df["customer_state"] == "RJ"), "total_price"].sum()
)

# Corridor B1: SE/S -> RJ (excluding RJ->RJ)
mask_to_rj = (df["seller_state"].isin(SE_S_ORIGINS)) & (df["customer_state"] == "RJ")
rj_orders = int(mask_to_rj.sum())
rj_late = int(df.loc[mask_to_rj, "is_late"].sum())
rj_late_rate = rj_late / rj_orders
rj_freight_ratio = df.loc[mask_to_rj, "total_freight"].sum() / df.loc[mask_to_rj, "total_price"].sum()
rj_price_sum = float(df.loc[mask_to_rj, "total_price"].sum())

# Corridor B2: SE/S -> Northeast
mask_to_ne = (df["seller_state"].isin(SE_S_ORIGINS)) & (df["customer_state"].isin(NE_STATES))
ne_orders = int(mask_to_ne.sum())
ne_late = int(df.loc[mask_to_ne, "is_late"].sum())
ne_late_rate = ne_late / ne_orders
ne_freight_ratio = df.loc[mask_to_ne, "total_freight"].sum() / df.loc[mask_to_ne, "total_price"].sum()
ne_price_sum = float(df.loc[mask_to_ne, "total_price"].sum())

# Realistic operational shift: 60% of high-velocity catalog fulfilled locally from RJ Hub & NE Hub (BA/CE)
# Benchmark post-hub late rate = Intra-State benchmark (6.60% for RJ, 6.30% SP->SP proxy for NE hub)
SHIFT_SHARE = 0.60
late_red_b_rj = int(round(SHIFT_SHARE * rj_orders * max(0.0, rj_late_rate - rj_intra_late)))
late_red_b_ne = int(round(SHIFT_SHARE * ne_orders * max(0.0, ne_late_rate - sp_intra_late)))
late_red_b = late_red_b_rj + late_red_b_ne

# Freight savings: RJ freight ratio drops from ~18.1% toward ~10% (conservative 50% of gap to intra-RJ 7.3%),
# NE freight ratio drops from ~22.6% toward ~13.3% (intra-SP benchmark)
freight_save_rj = SHIFT_SHARE * rj_price_sum * (rj_freight_ratio - 0.10)
freight_save_ne = SHIFT_SHARE * ne_price_sum * (ne_freight_ratio - 0.133)
freight_save_b = freight_save_rj + freight_save_ne

# Transit speed bonus on On-Time shifted orders too (median lead time drops ~7.7d in RJ, ~10d in NE -> +0.0271 stars/day!)
# Conservative: report direct late-flip review lift + note transit-speed upside
rev_lift_b_flip = (late_red_b * ATT_REV_PER_FLIP) / N_REV
# Speed bonus on non-late shifted orders (approx 7 days faster on RJ, 9 days faster on NE -> conservative 6d avg * 0.0271)
shifted_ontime_b = SHIFT_SHARE * ((rj_orders - rj_late) + (ne_orders - ne_late))
rev_lift_b_speed = (shifted_ontime_b * 6.0 * 0.0271) / N_REV
rev_lift_b_total = rev_lift_b_flip + rev_lift_b_speed
avoided_1star_b = int(round(late_red_b * ATT_1STAR_PER_FLIP))

# --- SCENARIO C: Combined (avoid double-counting orders in BOTH Scenario A and Scenario B!)
overlap_late_ab = int((flipped_a & (mask_to_rj | mask_to_ne)).sum() * SHIFT_SHARE)
late_red_c = late_red_a + late_red_b - overlap_late_ab
avoided_1star_c = int(round(late_red_c * ATT_1STAR_PER_FLIP))
rev_lift_c = ((late_red_c * ATT_REV_PER_FLIP) + (shifted_ontime_b * 6.0 * 0.0271)) / N_REV

sim_summary = {
    "baseline": {
        "clean_orders": N_TOT,
        "reviewed_orders": int(N_REV),
        "late_orders": BASE_LATE,
        "late_rate_pct": round(BASE_LATE_RATE, 2),
        "one_star_reviews": BASE_1STAR,
        "avg_review_score": round(BASE_AVG_REV, 4),
    },
    "scenario_a_seller_sla": {
        "target_sellers": n_target_sellers_a,
        "target_rule": "Active sellers (>=10 orders) with >=10% SLA breach rate",
        "late_orders_avoided": late_red_a,
        "late_reduction_pct_of_nat": round(100.0 * late_red_a / BASE_LATE, 2),
        "new_late_rate_pct": round(100.0 * (BASE_LATE - late_red_a) / N_TOT, 2),
        "avoided_1star_reviews": avoided_1star_a,
        "review_score_lift": round(rev_lift_a, 4),
        "new_avg_review": round(BASE_AVG_REV + rev_lift_a, 4),
        "gmv_directly_protected_brl": round(gmv_protected_a, 0),
        "full_all_seller_sla_ceiling_late_avoided": late_red_a_all,
    },
    "scenario_b_regional_hubs": {
        "shift_share_pct": int(SHIFT_SHARE * 100),
        "rj_corridor_orders": rj_orders,
        "rj_corridor_late": rj_late,
        "rj_corridor_late_rate_pct": round(100.0 * rj_late_rate, 2),
        "rj_intra_benchmark_pct": round(100.0 * rj_intra_late, 2),
        "rj_late_avoided": late_red_b_rj,
        "ne_corridor_orders": ne_orders,
        "ne_corridor_late": ne_late,
        "ne_corridor_late_rate_pct": round(100.0 * ne_late_rate, 2),
        "ne_intra_benchmark_pct": round(100.0 * sp_intra_late, 2),
        "ne_late_avoided": late_red_b_ne,
        "late_orders_avoided": late_red_b,
        "late_reduction_pct_of_nat": round(100.0 * late_red_b / BASE_LATE, 2),
        "new_late_rate_pct": round(100.0 * (BASE_LATE - late_red_b) / N_TOT, 2),
        "avoided_1star_reviews": avoided_1star_b,
        "review_score_lift_flip_only": round(rev_lift_b_flip, 4),
        "review_score_lift_with_speed": round(rev_lift_b_total, 4),
        "new_avg_review": round(BASE_AVG_REV + rev_lift_b_total, 4),
        "estimated_freight_savings_brl": round(freight_save_b, 0),
    },
    "scenario_c_combined": {
        "overlap_deducted": overlap_late_ab,
        "late_orders_avoided": late_red_c,
        "late_reduction_pct_of_nat": round(100.0 * late_red_c / BASE_LATE, 2),
        "new_late_rate_pct": round(100.0 * (BASE_LATE - late_red_c) / N_TOT, 2),
        "avoided_1star_reviews": avoided_1star_c,
        "review_score_lift": round(rev_lift_c, 4),
        "new_avg_review": round(BASE_AVG_REV + rev_lift_c, 4),
        "estimated_freight_savings_brl": round(freight_save_b, 0),
    },
}

print("\n=== WHAT-IF BUSINESS SIMULATION ===")
print(json.dumps(sim_summary, indent=2))

res = {
    "seller_segmentation": seg_df.to_dict(orient="records"),
    "top_15_breach_sellers": top_breach_df.to_dict(orient="records"),
    "pareto_breaches": pareto_df.to_dict(orient="records")[0],
    "simulation": sim_summary,
}
with open(OUT_DIR / "04_simulation_results.json", "w") as f:
    json.dump(res, f, indent=2, default=str)
print("\nSaved 04_simulation_results.json")
