import os
import json
import warnings
import duckdb
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing

warnings.filterwarnings("ignore")


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(DB_PATH), read_only=True)

# 1. ABC-XYZ Matrix via DuckDB SQL (Clean window: 2017-01-09 to 2018-08-19, 84 complete weeks)
abc_xyz_sql = """
WITH weeks AS (
    SELECT CAST(gs AS DATE) AS week_start
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-13', INTERVAL 7 DAY) t(gs)
),
cat_items AS (
    SELECT
        COALESCE(NULLIF(TRIM(p.category_en), ''), 'unknown') AS category,
        CAST(DATE_TRUNC('week', CAST(o.order_purchase_timestamp AS DATE)) AS DATE) AS week_start,
        CAST(o.order_purchase_timestamp AS DATE) AS order_date,
        oi.order_id,
        (oi.price + oi.freight_value) AS total_gmv,
        oi.price AS item_gmv
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    LEFT JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
),
cat_list AS (
    SELECT DISTINCT category FROM cat_items
),
cat_week_grid AS (
    SELECT c.category, w.week_start,
           COALESCE(SUM(ci.total_gmv), 0) AS wk_gmv,
           COALESCE(COUNT(DISTINCT ci.order_id), 0) AS wk_orders
    FROM cat_list c
    CROSS JOIN weeks w
    LEFT JOIN cat_items ci ON c.category = ci.category AND w.week_start = ci.week_start
    GROUP BY 1, 2
),
cat_stats AS (
    SELECT
        category,
        ROUND(SUM(wk_gmv), 2) AS total_gmv,
        SUM(wk_orders) AS total_orders,
        ROUND(AVG(wk_gmv), 2) AS avg_wk_gmv,
        ROUND(STDDEV_SAMP(wk_gmv), 2) AS sd_wk_gmv,
        ROUND(STDDEV_SAMP(wk_gmv) / NULLIF(AVG(wk_gmv), 0), 3) AS cv_wk_gmv
    FROM cat_week_grid
    GROUP BY 1
),
growth_stats AS (
    SELECT
        category,
        ROUND(SUM(CASE WHEN order_date BETWEEN DATE '2017-07-01' AND DATE '2017-12-31' THEN total_gmv ELSE 0 END), 2) AS gmv_h2_2017,
        ROUND(SUM(CASE WHEN order_date BETWEEN DATE '2018-01-01' AND DATE '2018-06-30' THEN total_gmv ELSE 0 END), 2) AS gmv_h1_2018
    FROM cat_items
    GROUP BY 1
),
ranked AS (
    SELECT
        cs.*,
        gs.gmv_h2_2017,
        gs.gmv_h1_2018,
        ROUND(100.0 * (gs.gmv_h1_2018 - gs.gmv_h2_2017) / NULLIF(gs.gmv_h2_2017, 0), 1) AS h1_18_vs_h2_17_pct,
        ROUND(100.0 * cs.total_gmv / SUM(cs.total_gmv) OVER (), 2) AS gmv_share_pct,
        ROUND(100.0 * SUM(cs.total_gmv) OVER (ORDER BY cs.total_gmv DESC)
              / SUM(cs.total_gmv) OVER (), 2) AS cum_gmv_pct
    FROM cat_stats cs
    LEFT JOIN growth_stats gs ON cs.category = gs.category
)
SELECT
    category,
    total_gmv,
    total_orders,
    gmv_share_pct,
    cum_gmv_pct,
    avg_wk_gmv,
    sd_wk_gmv,
    cv_wk_gmv,
    gmv_h2_2017,
    gmv_h1_2018,
    h1_18_vs_h2_17_pct,
    CASE
        WHEN cum_gmv_pct <= 80.0 THEN 'A'
        WHEN cum_gmv_pct <= 95.0 THEN 'B'
        ELSE 'C'
    END AS abc_class,
    CASE
        WHEN cv_wk_gmv <= 0.55 THEN 'X'
        WHEN cv_wk_gmv <= 0.90 THEN 'Y'
        ELSE 'Z'
    END AS xyz_class
FROM ranked
ORDER BY total_gmv DESC;
"""
abc_df = con.execute(abc_xyz_sql).df()
abc_df["abc_xyz"] = abc_df["abc_class"] + abc_df["xyz_class"]
abc_df.to_csv(OUT_DIR / "abc_xyz_categories.csv", index=False)

print("=== ABC-XYZ MATRIX COUNTS ===")
mat = pd.crosstab(abc_df["abc_class"], abc_df["xyz_class"], margins=True)
print(mat)
print("\n=== TOP 15 CATEGORIES (ABC-XYZ + H1 2018 vs H2 2017 GROWTH) ===")
print(abc_df.head(15)[["category", "total_gmv", "gmv_share_pct", "cum_gmv_pct", "cv_wk_gmv", "abc_xyz", "h1_18_vs_h2_17_pct"]].to_string(index=False))

# Check fastest growing & slowest Class A categories
class_a = abc_df[abc_df["abc_class"] == "A"].copy()
print("\n=== CLASS A CATEGORIES SORTED BY H1 2018 vs H2 2017 GROWTH ===")
print(class_a.sort_values("h1_18_vs_h2_17_pct", ascending=False)[["category", "total_gmv", "gmv_share_pct", "cv_wk_gmv", "abc_xyz", "h1_18_vs_h2_17_pct"]].to_string(index=False))

# 2. Category-Level Weekly Series & 12-Week Forward Forecast for Top 6 Revenue-Driving Categories
top6_cats = abc_df.head(6)["category"].tolist()
cat_wk_sql = f"""
WITH weeks AS (
    SELECT CAST(gs AS DATE) AS week_start
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-13', INTERVAL 7 DAY) t(gs)
),
cat_items AS (
    SELECT
        COALESCE(NULLIF(TRIM(p.category_en), ''), 'unknown') AS category,
        CAST(DATE_TRUNC('week', CAST(o.order_purchase_timestamp AS DATE)) AS DATE) AS week_start,
        SUM(oi.price + oi.freight_value) AS wk_gmv,
        COUNT(DISTINCT oi.order_id) AS wk_orders
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    LEFT JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'delivered'
      AND CAST(o.order_purchase_timestamp AS DATE) BETWEEN DATE '2017-01-09' AND DATE '2018-08-19'
    GROUP BY 1, 2
)
SELECT c.category, w.week_start, COALESCE(ci.wk_gmv, 0) AS wk_gmv, COALESCE(ci.wk_orders, 0) AS wk_orders
FROM (VALUES {', '.join([f"('{c}')" for c in top6_cats])}) AS c(category)
CROSS JOIN weeks w
LEFT JOIN cat_items ci ON c.category = ci.category AND w.week_start = ci.week_start
ORDER BY 1, 2;
"""
cat_wk_df = con.execute(cat_wk_sql).df()
cat_wk_df.to_csv(OUT_DIR / "top6_category_weekly.csv", index=False)

cat_forecasts = []
for cat in top6_cats:
    sub = cat_wk_df[cat_wk_df["category"] == cat].sort_values("week_start").reset_index(drop=True)
    y = sub["wk_gmv"].values.astype(float)
    # Winsorize Black Friday week (2017-11-20) and Strike week (2018-05-21) for clean baseline trend
    y_clean = y.copy()
    bf_idx = sub.index[sub["week_start"] == pd.Timestamp("2017-11-20")].tolist()
    st_idx = sub.index[sub["week_start"] == pd.Timestamp("2018-05-21")].tolist()
    for idx in bf_idx + st_idx:
        y_clean[idx] = np.median(y[max(0, idx - 4):idx])
    ets_c = ExponentialSmoothing(y_clean, trend="add", damped_trend=True, initialization_method="estimated").fit(optimized=True)
    fc_14 = np.maximum(0.0, ets_c.forecast(14))
    # 12-week Sep-Nov 2018 window = weeks index 2..13 (incl. conservative 2.20x BF week uplift on week 13!)
    fc_12_base = fc_14[2:14].copy()
    # Category-specific BF multiplier from 2017 (damped 0.85x for 2018 maturity, capped between 1.5x and 3.0x)
    bf_mult_2017 = float(y[bf_idx[0]] / np.mean(y[bf_idx[0] - 4:bf_idx[0]])) if bf_idx else 2.2
    bf_mult_2018 = float(np.clip(1.0 + 0.80 * (bf_mult_2017 - 1.0), 1.5, 3.0))
    fc_12_base[-1] *= bf_mult_2018  # Black Friday week (2018-11-19)
    recent_12w_actual = float(np.sum(y[-12:]))
    cat_forecasts.append({
        "category": cat,
        "recent_12w_gmv": round(recent_12w_actual, 2),
        "proj_12w_gmv_base": round(float(np.sum(fc_12_base)), 2),
        "proj_avg_wk_gmv": round(float(np.mean(fc_12_base[:-1])), 2),
        "proj_bf_wk_gmv": round(float(fc_12_base[-1]), 2),
        "bf_mult_2017": round(bf_mult_2017, 2),
        "bf_mult_2018_used": round(bf_mult_2018, 2),
        "abc_xyz": abc_df.loc[abc_df["category"] == cat, "abc_xyz"].values[0],
        "cv_wk_gmv": float(abc_df.loc[abc_df["category"] == cat, "cv_wk_gmv"].values[0]),
    })
cat_fc_df = pd.DataFrame(cat_forecasts)
cat_fc_df.to_csv(OUT_DIR / "top6_category_forecasts.csv", index=False)
print("\n=== TOP 6 CATEGORY 12-WEEK FORWARD FORECAST (SEP-NOV 2018, INCL. BF WEEK) ===")
print(cat_fc_df.to_string(index=False))

# 3. Full Marketplace Forward Forecast (14 weeks: 2018-08-20 to 2018-11-25)
# Weeks 1-2 = late Aug bridge; Weeks 3-14 = 12-week Sep-Nov 2018 planning window ending with Black Friday Week 2018!
daily = pd.read_csv(OUT_DIR / "daily_stl.csv", parse_dates=["order_date"]).sort_values("order_date").reset_index(drop=True)
holdout = pd.read_csv(OUT_DIR / "holdout_predictions_daily.csv", parse_dates=["order_date"])

# Clean shock days in full 588-day history for baseline Damped ETS fit
def clean_full(df, col):
    s = df[col].copy().astype(float)
    dt = df["order_date"]
    mask = ((dt >= pd.Timestamp("2017-11-24")) & (dt <= pd.Timestamp("2017-11-30"))) | \
           ((dt >= pd.Timestamp("2018-05-21")) & (dt <= pd.Timestamp("2018-05-31")))
    roll_med = s.shift(1).rolling(28, min_periods=7).median()
    s.loc[mask] = roll_med.loc[mask]
    return s

ets_gmv_full = ExponentialSmoothing(
    clean_full(daily, "delivered_gmv").values,
    trend="add", damped_trend=True, seasonal="add", seasonal_periods=7, initialization_method="estimated"
).fit(optimized=True)

ets_ord_full = ExponentialSmoothing(
    clean_full(daily, "orders").values,
    trend="add", damped_trend=True, seasonal="add", seasonal_periods=7, initialization_method="estimated"
).fit(optimized=True)

# 98 days = 14 complete weeks: 2018-08-20 (Mon) to 2018-11-25 (Sun)
fut_dates = pd.date_range("2018-08-20", periods=98, freq="D")
base_gmv_day = np.maximum(0.0, ets_gmv_full.forecast(98))
base_ord_day = np.maximum(0.0, ets_ord_full.forecast(98))

# Apply verified Calendar Payday effect (+2.0% early month 1-10, -2.5% late month 21-31 relative to mean)
dom = fut_dates.day
payday_adj = np.where(dom <= 10, 1.0196, np.where(dom >= 21, 0.9747, 1.0146))
payday_adj = payday_adj / np.mean(payday_adj)  # mean-preserving normalization
base_gmv_day = base_gmv_day * payday_adj
base_ord_day = base_ord_day * payday_adj

# Layer Black Friday 2018 (Fri 2018-11-23) + Sat-Sun Cyber Weekend (2018-11-24..25)
# Empirical 2017 multipliers: BF Day (Fri) = 6.35x GMV / 7.03x Orders; Sat = 2.57x GMV / 2.98x Orders; Sun = 1.90x GMV / 2.15x Orders
# For Base Case 2018 (mature scale damping = 80% of 2017 excess lift):
# BF Day: 1 + 0.80*(6.35-1) = 5.28x GMV (5.82x Orders); Sat: 2.26x GMV (2.58x Orders); Sun: 1.72x GMV (1.92x Orders)
bf_gmv_mult = np.ones(98)
bf_ord_mult = np.ones(98)
for i, dt in enumerate(fut_dates):
    if dt == pd.Timestamp("2018-11-23"):  # Black Friday 2018
        bf_gmv_mult[i] = 5.28
        bf_ord_mult[i] = 5.82
    elif dt == pd.Timestamp("2018-11-24"):  # Cyber Saturday
        bf_gmv_mult[i] = 2.26
        bf_ord_mult[i] = 2.58
    elif dt == pd.Timestamp("2018-11-25"):  # Cyber Sunday
        bf_gmv_mult[i] = 1.72
        bf_ord_mult[i] = 1.92

fc_daily = pd.DataFrame({
    "order_date": fut_dates,
    "week_start": fut_dates - pd.to_timedelta(fut_dates.dayofweek, unit="D"),
    "base_gmv_no_bf": np.round(base_gmv_day, 2),
    "base_gmv": np.round(base_gmv_day * bf_gmv_mult, 2),
    "base_orders": np.round(base_ord_day * bf_ord_mult, 1),
})

# Aggregate to 14 forward weeks
fc_weekly = fc_daily.groupby("week_start", as_index=False).agg(
    base_gmv_no_bf=("base_gmv_no_bf", "sum"),
    base_gmv=("base_gmv", "sum"),
    base_orders=("base_orders", "sum"),
)
fc_weekly["is_12w_window"] = fc_weekly["week_start"] >= pd.Timestamp("2018-09-03")
fc_weekly["is_bf_week"] = fc_weekly["week_start"] == pd.Timestamp("2018-11-19")

# Empirical Residual Bootstrap for 80% and 95% Weekly Prediction Intervals
# Use weekly relative errors from our 11-week holdout for the winning model (Holt-Winters ETS Damped)
wk_ho = holdout.groupby("week_start")[["delivered_gmv", "Holt-Winters ETS (Damped)"]].sum()
rel_errs = (wk_ho["delivered_gmv"].values - wk_ho["Holt-Winters ETS (Damped)"].values) / wk_ho["Holt-Winters ETS (Damped)"].values
# Center relative errors around 0 for unbiased uncertainty band around point forecast, keep empirical spread
rel_sd = float(np.std(rel_errs, ddof=1))

rng = np.random.default_rng(42)
n_sim = 2000
n_wks = len(fc_weekly)
sim_gmv = np.zeros((n_sim, n_wks))
for w in range(n_wks):
    # Mild horizon uncertainty growth: 0.85 to 1.25 across 14 weeks; wider +20% uncertainty on BF event week
    h_scale = 0.85 + 0.40 * (w / (n_wks - 1))
    if fc_weekly.loc[w, "is_bf_week"]:
        h_scale *= 1.25
    drawn = rng.choice(rel_errs - np.mean(rel_errs), size=n_sim, replace=True) * h_scale
    sim_gmv[:, w] = np.maximum(0.0, fc_weekly.loc[w, "base_gmv"] * (1.0 + drawn))

fc_weekly["lo_95"] = np.round(np.percentile(sim_gmv, 2.5, axis=0), 2)
fc_weekly["lo_80"] = np.round(np.percentile(sim_gmv, 10.0, axis=0), 2)
fc_weekly["hi_80"] = np.round(np.percentile(sim_gmv, 90.0, axis=0), 2)
fc_weekly["hi_95"] = np.round(np.percentile(sim_gmv, 97.5, axis=0), 2)
fc_weekly["base_gmv"] = np.round(fc_weekly["base_gmv"], 2)
fc_weekly["base_orders"] = np.round(fc_weekly["base_orders"], 0).astype(int)

fc_daily.to_csv(OUT_DIR / "forward_forecast_daily.csv", index=False)
fc_weekly.to_csv(OUT_DIR / "forward_forecast_weekly.csv", index=False)

# 12-Week Sep-Nov 2018 Window (2018-09-03 to 2018-11-25)
w12 = fc_weekly[fc_weekly["is_12w_window"]].copy()
w12_sims = sim_gmv[:, fc_weekly["is_12w_window"].values].sum(axis=1)
base_12w_gmv = float(w12["base_gmv"].sum())
base_12w_ord = int(w12["base_orders"].sum())
base_bf_wk_gmv = float(w12.loc[w12["is_bf_week"], "base_gmv"].values[0])
base_bf_wk_ord = int(w12.loc[w12["is_bf_week"], "base_orders"].values[0])
base_bf_wk_hi95 = float(w12.loc[w12["is_bf_week"], "hi_95"].values[0])
norm_wk_gmv = float(w12.loc[~w12["is_bf_week"], "base_gmv"].mean())
norm_wk_ord = float(w12.loc[~w12["is_bf_week"], "base_orders"].mean())

# 3 Executive Planning Scenarios for 12-Week Sep-Nov 2018 Window
# 1. Conservative (Macro Slowdown -10% baseline & softer BF 1.65x week)
# 2. Base Case (Damped ETS + Payday + 2018 Damped BF Multiplier ~1.84x week / 5.28x BF Day)
# 3. Upside (Promo + Retention Lift +8% from Proyek 2 Champions/Repeat + Full 2017 BF Intensity ~2.25x week)
bf_wk_no_bf = float(w12.loc[w12["is_bf_week"], "base_gmv_no_bf"].values[0])
bf_wk_mult_base = base_bf_wk_gmv / bf_wk_no_bf

scenarios = []
# Conservative: -10% normal weeks, -15% on BF week
cons_norm_gmv = float(w12.loc[~w12["is_bf_week"], "base_gmv"].sum()) * 0.90
cons_bf_gmv = base_bf_wk_gmv * 0.85
cons_total_gmv = cons_norm_gmv + cons_bf_gmv
cons_total_ord = int(round(base_12w_ord * (cons_total_gmv / base_12w_gmv)))
cons_bf_ord = int(round(base_bf_wk_ord * 0.85))
cons_bf_day_ord = int(round(fc_daily.loc[fc_daily["order_date"] == "2018-11-23", "base_orders"].values[0] * 0.85))

# Base Case
base_bf_day_ord = int(round(fc_daily.loc[fc_daily["order_date"] == "2018-11-23", "base_orders"].values[0]))

# Upside: +8% normal weeks (retention/cross-sell lift from Proyek 2) & +20% stronger BF week (full 2017 intensity)
up_norm_gmv = float(w12.loc[~w12["is_bf_week"], "base_gmv"].sum()) * 1.08
up_bf_gmv = base_bf_wk_gmv * 1.20
up_total_gmv = up_norm_gmv + up_bf_gmv
up_total_ord = int(round(base_12w_ord * (up_total_gmv / base_12w_gmv)))
up_bf_ord = int(round(base_bf_wk_ord * 1.20))
up_bf_day_ord = int(round(base_bf_day_ord * 1.20))

for s_name, tot_gmv, tot_ord, bf_gmv, bf_ord, bf_day_ord, note in [
    ("Konservatif (Slowdown -10%)", cons_total_gmv, cons_total_ord, cons_bf_gmv, cons_bf_ord, cons_bf_day_ord,
     "Perlambatan makro & promo BF lebih moderat"),
    ("Base Case (ETS + Kalender)", base_12w_gmv, base_12w_ord, base_bf_wk_gmv, base_bf_wk_ord, base_bf_day_ord,
     "Tren damped 2018 + siklus gajian + BF teredam 80%"),
    ("Upside (Promo + Retensi P2)", up_total_gmv, up_total_ord, up_bf_gmv, up_bf_ord, up_bf_day_ord,
     "Lift retensi +8% (Proyek 2) & intensitas penuh BF 2017"),
]:
    safety_stock_mult = bf_ord / norm_wk_ord
    carrier_daily_peak = bf_day_ord
    carrier_mult_vs_norm = bf_day_ord / (norm_wk_ord / 7.0)
    scenarios.append({
        "scenario": s_name,
        "total_12w_gmv": round(tot_gmv, 2),
        "total_12w_orders": tot_ord,
        "bf_week_gmv": round(bf_gmv, 2),
        "bf_week_orders": bf_ord,
        "bf_peak_day_orders": bf_day_ord,
        "stock_buffer_vs_norm_wk": round(safety_stock_mult, 2),
        "carrier_peak_mult_vs_norm_day": round(carrier_mult_vs_norm, 2),
        "note": note,
    })

scen_df = pd.DataFrame(scenarios)
scen_df.to_csv(OUT_DIR / "planning_scenarios.csv", index=False)

print("\n=== 12-WEEK FORWARD FORECAST (SEP-NOV 2018: 2018-09-03 to 2018-11-25) ===")
print(w12[["week_start", "base_gmv", "lo_80", "hi_80", "lo_95", "hi_95", "base_orders", "is_bf_week"]].to_string(index=False))
print(f"\nBase 12-Week Total GMV: R$ {base_12w_gmv:,.2f} (80% PI: R$ {np.percentile(w12_sims, 10):,.2f} - R$ {np.percentile(w12_sims, 90):,.2f} | 95% PI: R$ {np.percentile(w12_sims, 2.5):,.2f} - R$ {np.percentile(w12_sims, 97.5):,.2f})")
print(f"Base 12-Week Total Orders: {base_12w_ord:,}")
print(f"Normal Weekly Mean (11 non-BF wks): R$ {norm_wk_gmv:,.2f} ({norm_wk_ord:,.0f} orders/wk, {norm_wk_ord/7:,.1f} orders/day)")
print(f"Black Friday Peak Week (2018-11-19): R$ {base_bf_wk_gmv:,.2f} ({base_bf_wk_ord:,} orders, {bf_wk_mult_base:.2f}x normal wk, 95% UB: R$ {base_bf_wk_hi95:,.2f})")
print(f"Black Friday Single Day (2018-11-23): {base_bf_day_ord:,} orders ({base_bf_day_ord/(norm_wk_ord/7):.2f}x normal day)")

print("\n=== 3 EXECUTIVE PLANNING SCENARIOS ===")
print(scen_df[["scenario", "total_12w_gmv", "total_12w_orders", "bf_week_gmv", "bf_week_orders", "bf_peak_day_orders", "stock_buffer_vs_norm_wk", "carrier_peak_mult_vs_norm_day"]].to_string(index=False))

summary = {
    "abc_xyz_counts": mat.to_dict(),
    "total_categories": int(len(abc_df)),
    "class_a_count": int((abc_df["abc_class"] == "A").sum()),
    "class_b_count": int((abc_df["abc_class"] == "B").sum()),
    "class_c_count": int((abc_df["abc_class"] == "C").sum()),
    "ax_count": int((abc_df["abc_xyz"] == "AX").sum()),
    "ay_count": int((abc_df["abc_xyz"] == "AY").sum()),
    "az_count": int((abc_df["abc_xyz"] == "AZ").sum()),
    "top6_forecasts": cat_forecasts,
    "forecast_window": "2018-09-03 s.d. 2018-11-25 (12 minggu penuh, mencakup Black Friday 2018)",
    "base_12w_gmv": round(base_12w_gmv, 2),
    "base_12w_gmv_lo80": round(float(np.percentile(w12_sims, 10)), 2),
    "base_12w_gmv_hi80": round(float(np.percentile(w12_sims, 90)), 2),
    "base_12w_gmv_lo95": round(float(np.percentile(w12_sims, 2.5)), 2),
    "base_12w_gmv_hi95": round(float(np.percentile(w12_sims, 97.5)), 2),
    "base_12w_orders": base_12w_ord,
    "norm_wk_gmv": round(norm_wk_gmv, 2),
    "norm_wk_orders": round(norm_wk_ord, 1),
    "bf_wk_gmv_base": round(base_bf_wk_gmv, 2),
    "bf_wk_gmv_hi95": round(base_bf_wk_hi95, 2),
    "bf_wk_orders_base": base_bf_wk_ord,
    "bf_wk_mult_base": round(bf_wk_mult_base, 2),
    "bf_day_orders_base": base_bf_day_ord,
    "weekly_rel_err_sd": round(rel_sd, 4),
    "scenarios": scenarios,
}
with open(OUT_DIR / "04_abc_forward_summary.json", "w") as f:
    json.dump(summary, f, indent=2)
print("Saved 04_abc_forward_summary.json successfully.")
