import os
import json
import pandas as pd
import numpy as np
from statsmodels.tsa.seasonal import STL


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

daily = pd.read_csv(OUT_DIR / "daily_clean_ts.csv", parse_dates=["order_date"])
daily = daily.sort_values("order_date").reset_index(drop=True)

# 1. STL Decomposition on Daily Delivered GMV (period=7, robust=True so Black Friday doesn't distort trend/seasonal!)
stl_gmv = STL(daily["delivered_gmv"].values, period=7, robust=True).fit()
daily["stl_trend"] = np.round(stl_gmv.trend, 2)
daily["stl_seasonal"] = np.round(stl_gmv.seasonal, 2)
daily["stl_resid"] = np.round(stl_gmv.resid, 2)

# Strength of Trend and Seasonality (Hyndman & Athanasopoulos formula)
var_resid = np.var(stl_gmv.resid)
var_trend_resid = np.var(stl_gmv.trend + stl_gmv.resid)
var_seas_resid = np.var(stl_gmv.seasonal + stl_gmv.resid)
trend_strength = max(0.0, 1.0 - var_resid / var_trend_resid)
seasonal_strength = max(0.0, 1.0 - var_resid / var_seas_resid)
print(f"STL Trend Strength: {trend_strength:.4f} | Weekly Seasonal Strength: {seasonal_strength:.4f}")

# Save daily with STL
daily.to_csv(OUT_DIR / "daily_stl.csv", index=False)

# 2. Day-of-Week Profile (excluding Black Friday week 2017-11-24..2017-11-30 so normal weekly seasonality is unbiased)
normal_days = daily[~daily["order_date"].between("2017-11-24", "2017-11-30")].copy()
dow_names = {1: "Senin", 2: "Selasa", 3: "Rabu", 4: "Kamis", 5: "Jumat", 6: "Sabtu", 7: "Minggu"}
dow_df = normal_days.groupby("iso_dow").agg(
    days=("orders", "count"),
    avg_orders=("orders", "mean"),
    avg_gmv=("delivered_gmv", "mean"),
    avg_aov=("aov", "mean"),
).reset_index()
dow_df["day_name"] = dow_df["iso_dow"].map(dow_names)
dow_df["orders_idx"] = np.round(100.0 * dow_df["avg_orders"] / dow_df["avg_orders"].mean(), 2)
dow_df["gmv_idx"] = np.round(100.0 * dow_df["avg_gmv"] / dow_df["avg_gmv"].mean(), 2)
dow_df["avg_orders"] = np.round(dow_df["avg_orders"], 2)
dow_df["avg_gmv"] = np.round(dow_df["avg_gmv"], 2)
dow_df["avg_aov"] = np.round(dow_df["avg_aov"], 2)
dow_df.to_csv(OUT_DIR / "dow_profile.csv", index=False)
print("\n=== DAY-OF-WEEK PROFILE (EXCL. BLACK FRIDAY WEEK) ===")
print(dow_df[["iso_dow", "day_name", "avg_orders", "orders_idx", "avg_gmv", "gmv_idx", "avg_aov"]].to_string(index=False))

# Peak vs Trough DOW
peak_dow = dow_df.loc[dow_df["avg_gmv"].idxmax()]
trough_dow = dow_df.loc[dow_df["avg_gmv"].idxmin()]
weekday_gmv = normal_days[normal_days["iso_dow"] <= 5]["delivered_gmv"].mean()
weekend_gmv = normal_days[normal_days["iso_dow"] >= 6]["delivered_gmv"].mean()
weekday_orders = normal_days[normal_days["iso_dow"] <= 5]["orders"].mean()
weekend_orders = normal_days[normal_days["iso_dow"] >= 6]["orders"].mean()
print(f"Peak DOW: {peak_dow['day_name']} (R$ {peak_dow['avg_gmv']:,.2f}, idx {peak_dow['gmv_idx']})")
print(f"Trough DOW: {trough_dow['day_name']} (R$ {trough_dow['avg_gmv']:,.2f}, idx {trough_dow['gmv_idx']})")
print(f"Peak/Trough ratio: {peak_dow['avg_gmv']/trough_dow['avg_gmv']:.2f}x | Weekday vs Weekend GMV: +{100*(weekday_gmv/weekend_gmv - 1):.1f}%")

# 3. Day-of-Month / Brazilian Payday Cycle (using STL detrended ratio to avoid growth-trend bias!)
# Compute relative index = actual / stl_trend for each day (excluding BF week)
normal_days["gmv_rel_trend"] = normal_days["delivered_gmv"] / normal_days["stl_trend"]
dom_df = normal_days.groupby("dom").agg(
    days=("orders", "count"),
    avg_orders=("orders", "mean"),
    avg_gmv=("delivered_gmv", "mean"),
    rel_trend_idx=("gmv_rel_trend", lambda s: round(100.0 * s.mean(), 2)),
).reset_index()
dom_df["avg_orders"] = np.round(dom_df["avg_orders"], 2)
dom_df["avg_gmv"] = np.round(dom_df["avg_gmv"], 2)
dom_df.to_csv(OUT_DIR / "dom_profile.csv", index=False)

# Period buckets (1-10 Awal Bulan/Payday, 11-20 Tengah Bulan, 21-31 Akhir Bulan)
normal_days["month_phase"] = pd.cut(
    normal_days["dom"], bins=[0, 10, 20, 31],
    labels=["Awal Bulan (Tgl 1-10)", "Tengah Bulan (Tgl 11-20)", "Akhir Bulan (Tgl 21-31)"]
)
phase_df = normal_days.groupby("month_phase", observed=False).agg(
    days=("orders", "count"),
    avg_orders=("orders", "mean"),
    avg_gmv=("delivered_gmv", "mean"),
    rel_trend_idx=("gmv_rel_trend", lambda s: round(100.0 * s.mean(), 2)),
).reset_index()
print("\n=== PAYDAY / MONTH-PHASE PROFILE (DETRENDED RELATIVE TO STL TREND) ===")
print(phase_df.to_string(index=False))

# Also check Brazilian Quinto Dia Util (Days 1-8) vs Late Month (Days 22-31)
early_idx = normal_days[normal_days["dom"].between(1, 10)]["gmv_rel_trend"].mean()
late_idx = normal_days[normal_days["dom"].between(21, 31)]["gmv_rel_trend"].mean()
payday_lift_pct = 100.0 * (early_idx / late_idx - 1.0)
print(f"Payday Lift (Detrended Days 1-10 vs 21-31): {payday_lift_pct:+.2f}%")

# 4. Event Shock Quantification (exact baseline = prior 28 days before each event!)
def eval_event(name, start_dt, end_dt, base_start, base_end):
    ev = daily[daily["order_date"].between(start_dt, end_dt)]
    bs = daily[daily["order_date"].between(base_start, base_end)]
    ev_ord = ev["orders"].mean()
    bs_ord = bs["orders"].mean()
    ev_gmv = ev["delivered_gmv"].mean()
    bs_gmv = bs["delivered_gmv"].mean()
    return {
        "event": name,
        "window": f"{start_dt} s.d. {end_dt}",
        "days": int(len(ev)),
        "total_orders": int(ev["orders"].sum()),
        "total_gmv": round(float(ev["delivered_gmv"].sum()), 2),
        "avg_daily_orders": round(float(ev_ord), 1),
        "baseline_daily_orders": round(float(bs_ord), 1),
        "orders_mult": round(float(ev_ord / bs_ord), 2),
        "orders_pct_diff": round(float(100.0 * (ev_ord / bs_ord - 1.0)), 1),
        "avg_daily_gmv": round(float(ev_gmv), 2),
        "baseline_daily_gmv": round(float(bs_gmv), 2),
        "gmv_mult": round(float(ev_gmv / bs_gmv), 2),
        "gmv_pct_diff": round(float(100.0 * (ev_gmv / bs_gmv - 1.0)), 1),
    }

events = [
    eval_event("Black Friday 2017 (Puncak 1 Hari)", "2017-11-24", "2017-11-24", "2017-10-27", "2017-11-23"),
    eval_event("Cyber Week 2017 (7 Hari BF+Cyber)", "2017-11-24", "2017-11-30", "2017-10-27", "2017-11-23"),
    eval_event("Post-BF Hangover (1-14 Des 2017)", "2017-12-01", "2017-12-14", "2017-10-27", "2017-11-23"),
    eval_event("Late Dec Holiday Dip (15-31 Des 2017)", "2017-12-15", "2017-12-31", "2017-10-27", "2017-11-23"),
    eval_event("Carnival 2018 (9-14 Feb 2018)", "2018-02-09", "2018-02-14", "2018-01-12", "2018-02-08"),
    eval_event("Pra-Dia das Maes 2018 (1-12 Mei 2018)", "2018-05-01", "2018-05-12", "2018-04-03", "2018-04-30"),
    eval_event("Mogok Sopir Truk Brasil (21-31 Mei 2018)", "2018-05-21", "2018-05-31", "2018-04-23", "2018-05-20"),
    eval_event("Pra-Dia dos Namorados 2018 (1-11 Jun)", "2018-06-01", "2018-06-11", "2018-05-04", "2018-05-31"),
]
events_df = pd.DataFrame(events)
events_df.to_csv(OUT_DIR / "event_shocks.csv", index=False)
print("\n=== EVENT SHOCK QUANTIFICATION (vs PRIOR 28-DAY BASELINE) ===")
print(events_df[["event", "days", "avg_daily_orders", "baseline_daily_orders", "orders_mult", "avg_daily_gmv", "baseline_daily_gmv", "gmv_mult", "gmv_pct_diff"]].to_string(index=False))

# Check exact top 5 highest-GMV single days in the entire clean dataset
top5_days = daily.nlargest(5, "delivered_gmv")[["order_date", "orders", "delivered_gmv", "aov"]]
print("\n=== TOP 5 SINGLE DAYS BY DELIVERED GMV ===")
print(top5_days.to_string(index=False))

summary = {
    "trend_strength": round(float(trend_strength), 4),
    "seasonal_strength": round(float(seasonal_strength), 4),
    "peak_dow": peak_dow["day_name"],
    "peak_dow_gmv": float(peak_dow["avg_gmv"]),
    "peak_dow_orders": float(peak_dow["avg_orders"]),
    "peak_dow_idx": float(peak_dow["gmv_idx"]),
    "trough_dow": trough_dow["day_name"],
    "trough_dow_gmv": float(trough_dow["avg_gmv"]),
    "trough_dow_orders": float(trough_dow["avg_orders"]),
    "trough_dow_idx": float(trough_dow["gmv_idx"]),
    "peak_trough_ratio": round(float(peak_dow["avg_gmv"] / trough_dow["avg_gmv"]), 2),
    "weekday_vs_weekend_gmv_pct": round(float(100.0 * (weekday_gmv / weekend_gmv - 1.0)), 1),
    "weekday_vs_weekend_orders_pct": round(float(100.0 * (weekday_orders / weekend_orders - 1.0)), 1),
    "payday_lift_days1_10_vs_21_31_pct": round(float(payday_lift_pct), 2),
    "month_phases": phase_df.to_dict(orient="records"),
    "events": events,
    "top5_days": top5_days.assign(order_date=top5_days["order_date"].astype(str)).to_dict(orient="records"),
}
with open(OUT_DIR / "02_decomposition_summary.json", "w") as f:
    json.dump(summary, f, indent=2)
print("Saved 02_decomposition_summary.json successfully.")
