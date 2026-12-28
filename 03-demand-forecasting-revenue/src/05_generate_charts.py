import os
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.ticker as mtick
from matplotlib.patches import Patch


# Global Portfolio Style (matches Proyek 1 & 2)

from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.titlesize": 10.0,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.5,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})

NAVY = "#0F2942"
TEAL = "#0D9488"
AMBER = "#D97706"
CRIMSON = "#DC2626"
SLATE = "#64748B"
BLUE = "#2563EB"
LIGHT_BG = "#F8FAFC"

# Load data
raw_daily = pd.read_csv(OUT_DIR / "daily_raw_ts.csv", parse_dates=["order_date"])
daily_stl = pd.read_csv(OUT_DIR / "daily_stl.csv", parse_dates=["order_date"])
weekly_ts = pd.read_csv(OUT_DIR / "weekly_clean_ts.csv", parse_dates=["week_start"])
dow_df = pd.read_csv(OUT_DIR / "dow_profile.csv")
dom_df = pd.read_csv(OUT_DIR / "dom_profile.csv")
events_df = pd.read_csv(OUT_DIR / "event_shocks.csv")
holdout_df = pd.read_csv(OUT_DIR / "holdout_predictions_daily.csv", parse_dates=["order_date", "week_start"])
bt_daily = pd.read_csv(OUT_DIR / "backtest_daily_gmv.csv")
bt_weekly = pd.read_csv(OUT_DIR / "backtest_weekly_gmv.csv")
ridge_imp = pd.read_csv(OUT_DIR / "ridge_feature_importance.csv")
abc_df = pd.read_csv(OUT_DIR / "abc_xyz_categories.csv")
fc_wk = pd.read_csv(OUT_DIR / "forward_forecast_weekly.csv", parse_dates=["week_start"])
scen_df = pd.read_csv(OUT_DIR / "planning_scenarios.csv")

# ==============================================================================
# CHART 1: Daily GMV Time Series, Moving Average, Truncation Zones & Event Shocks
# ==============================================================================
fig, ax = plt.subplots(figsize=(10.5, 4.4), dpi=300)

# Shaded truncation zones
ax.axvspan(pd.Timestamp("2016-09-01"), pd.Timestamp("2017-01-08"), color="#FEE2E2", alpha=0.75, zorder=0)
ax.axvspan(pd.Timestamp("2018-08-20"), pd.Timestamp("2018-10-20"), color="#FEE2E2", alpha=0.75, zorder=0)

# Raw truncated tail points
left_raw = raw_daily[raw_daily["order_date"] < pd.Timestamp("2017-01-09")]
right_raw = raw_daily[raw_daily["order_date"] > pd.Timestamp("2018-08-19")]
ax.plot(left_raw["order_date"], left_raw["deliv_gmv"] / 1000.0, color=CRIMSON, lw=0.8, alpha=0.65, label="Zona Truncation (Dikeluarkan)")
ax.plot(right_raw["order_date"], right_raw["deliv_gmv"] / 1000.0, color=CRIMSON, lw=0.9, alpha=0.75)

# Clean daily GMV & 28-day MA
ax.plot(daily_stl["order_date"], daily_stl["delivered_gmv"] / 1000.0, color="#94A3B8", lw=0.85, alpha=0.78, label="GMV Harian Aktual (588 Hari Bersih)")
ax.plot(daily_stl["order_date"], daily_stl["gmv_ma28"] / 1000.0, color=NAVY, lw=2.2, label="Moving Average 28-Hari (MA-28)")

# Annotations
ax.annotate(
    "Black Friday 2017\nR$ 175,3 rb (6,35x baseline)\n1.147 pesanan/hari",
    xy=(pd.Timestamp("2017-11-24"), 175.32),
    xytext=(pd.Timestamp("2017-07-05"), 148),
    fontsize=7.8, fontweight="bold", color=NAVY,
    bbox=dict(boxstyle="round,pad=0.35", fc="#FEF3C7", ec=AMBER, lw=0.9),
    arrowprops=dict(arrowstyle="->", color=AMBER, lw=1.3, connectionstyle="arc3,rad=-0.12")
)
ax.annotate(
    "Mogok Sopir Truk Brasil\n(21-31 Mei 2018: -43,4% GMV)",
    xy=(pd.Timestamp("2018-05-26"), 16.0),
    xytext=(pd.Timestamp("2018-01-12"), 96),
    fontsize=7.6, fontweight="bold", color=CRIMSON,
    bbox=dict(boxstyle="round,pad=0.3", fc="#FEF2F2", ec=CRIMSON, lw=0.85),
    arrowprops=dict(arrowstyle="->", color=CRIMSON, lw=1.2, connectionstyle="arc3,rad=0.18")
)
ax.text(pd.Timestamp("2016-11-05"), 122, "Truncated\n(Pilot/Kosong)\n311 ord", fontsize=7.0, color=CRIMSON, ha="center", fontweight="bold")
ax.text(pd.Timestamp("2018-09-18"), 122, "Truncated\n(Tebing Cutoff)\n1.170 ord", fontsize=7.0, color=CRIMSON, ha="center", fontweight="bold")

# Vertical boundary lines
ax.axvline(pd.Timestamp("2017-01-09"), color=CRIMSON, ls=":", lw=1.1)
ax.axvline(pd.Timestamp("2018-08-19"), color=CRIMSON, ls=":", lw=1.1)

ax.set_title("Audit Deret Waktu GMV Harian Olist: Pembersihan Batas Temporal & Kejutan Event (2016-2018)", pad=10, color=NAVY)
ax.set_ylabel("Delivered GMV Harian (R$ Ribu)")
ax.set_ylim(0, 195)
ax.set_xlim(pd.Timestamp("2016-09-01"), pd.Timestamp("2018-10-20"))
ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
ax.yaxis.set_major_formatter(mtick.FormatStrFormatter("R$ %.0f rb"))
ax.grid(True, axis="y", alpha=0.7)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)
ax.legend(loc="upper left", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=7.6)

plt.tight_layout()
plt.savefig(CHART_DIR / "chart1_timeseries_audit.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 2: STL Trend + Day-of-Week + Payday Cycle + Event Shock Multipliers
# ==============================================================================
fig, axes = plt.subplots(2, 2, figsize=(10.5, 6.2), dpi=300)

# Panel A: STL Trend
ax = axes[0, 0]
ax.plot(daily_stl["order_date"], daily_stl["stl_trend"] / 1000.0, color=NAVY, lw=2.2, label="Komponen Tren STL (Robust)")
ax.fill_between(daily_stl["order_date"], 0, daily_stl["stl_trend"] / 1000.0, color=TEAL, alpha=0.12)
ax.axhline(36.0, color=AMBER, ls="--", lw=1.0, alpha=0.8)
ax.text(pd.Timestamp("2018-01-10"), 45.2, "Plateau 2018 (~R$ 36-38 rb/hari)", fontsize=7.2, color=AMBER, fontweight="bold")
ax.set_title("A. Komponen Tren STL (Kekuatan Tren = 0,735)", color=NAVY, fontsize=9.2)
ax.set_ylabel("Tren GMV (R$ Ribu/Hari)")
ax.set_ylim(0, 50)
ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
ax.grid(True, axis="y", alpha=0.6)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

# Panel B: Day-of-Week Seasonality Index
ax = axes[0, 1]
colors_dow = [NAVY if idx >= 110 else (TEAL if idx >= 100 else (SLATE if idx >= 90 else CRIMSON)) for idx in dow_df["gmv_idx"]]
bars = ax.bar(dow_df["day_name"], dow_df["gmv_idx"], color=colors_dow, width=0.62, edgecolor="white")
ax.axhline(100, color="#334155", ls="--", lw=0.9)
for b, v in zip(bars, dow_df["gmv_idx"]):
    ax.text(b.get_x() + b.get_width()/2, v + 1.8, f"{v:.1f}", ha="center", va="bottom", fontsize=7.4, fontweight="bold", color=NAVY)
ax.set_title("B. Pola Hari dalam Minggu (Weekday +35,4% vs Weekend)", color=NAVY, fontsize=9.2)
ax.set_ylabel("Indeks GMV (Rata-rata = 100)")
ax.set_ylim(0, 132)
ax.grid(True, axis="y", alpha=0.6)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

# Panel C: Day-of-Month Payday Cycle (Detrended)
ax = axes[1, 0]
dom_colors = [TEAL if d <= 10 else (NAVY if d <= 20 else AMBER) for d in dom_df["dom"]]
ax.bar(dom_df["dom"], dom_df["rel_trend_idx"], color=dom_colors, width=0.75, alpha=0.85)
ax.axhline(100, color="#334155", ls="--", lw=0.9)
ax.axvspan(0.5, 10.5, color=TEAL, alpha=0.08)
ax.text(6.6, 114.8, "Awal Bulan (1-10)\nIndeks 102,0 (+4,6%)", ha="center", fontsize=6.9, fontweight="bold", color=TEAL)
ax.text(26.0, 114.5, "Akhir Bulan (21-31)\nIndeks: 97,5", ha="center", fontsize=7.1, fontweight="bold", color=AMBER)
ax.set_title("C. Efek Gajian Brasil (Detrended Day-of-Month)", color=NAVY, fontsize=9.2)
ax.set_xlabel("Tanggal dalam Bulan (1-31)")
ax.set_ylabel("Indeks Relatif terhadap Tren STL")
ax.set_ylim(82, 121)
ax.set_xticks([1, 5, 10, 15, 20, 25, 31])
ax.grid(True, axis="y", alpha=0.6)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

# Panel D: Event Shock Multipliers (% vs prior 28-day baseline, excl. 1-day BF bar cap noted cleanly)
ax = axes[1, 1]
ev_plot = events_df[events_df["event"] != "Black Friday 2017 (Puncak 1 Hari)"].copy()
short_names = {
    "Cyber Week 2017 (7 Hari BF+Cyber)": "Cyber Week 2017 (7h)",
    "Post-BF Hangover (1-14 Des 2017)": "Pasca-BF Halo (1-14 Des)",
    "Pra-Dia das Maes 2018 (1-12 Mei 2018)": "Pra-Hari Ibu 2018",
    "Pra-Dia dos Namorados 2018 (1-11 Jun)": "Pra-Valentine Brasil",
    "Carnival 2018 (9-14 Feb 2018)": "Karnaval 2018",
    "Late Dec Holiday Dip (15-31 Des 2017)": "Akhir Des (15-31 Des)",
    "Mogok Sopir Truk Brasil (21-31 Mei 2018)": "Mogok Truk Mei 2018",
}
ev_plot["short"] = ev_plot["event"].map(short_names)
ev_plot = ev_plot.sort_values("gmv_pct_diff")
ev_cols = [CRIMSON if v < 0 else (AMBER if v > 100 else TEAL) for v in ev_plot["gmv_pct_diff"]]
bars = ax.barh(ev_plot["short"], ev_plot["gmv_pct_diff"], color=ev_cols, height=0.62)
ax.axvline(0, color="#334155", lw=0.9)
for b, v in zip(bars, ev_plot["gmv_pct_diff"]):
    xpos = v + 3.5 if v >= 0 else v - 3.5
    ha = "left" if v >= 0 else "right"
    ax.text(xpos, b.get_y() + b.get_height()/2, f"{v:+.1f}%", va="center", ha=ha, fontsize=7.3, fontweight="bold", color=NAVY)
ax.text(0.98, 0.08, "Catatan: Puncak 1-Hari BF 2017\n= +535,2% GMV (6,35x baseline)", transform=ax.transAxes,
        ha="right", va="bottom", fontsize=7.0, fontweight="bold", color=AMBER,
        bbox=dict(boxstyle="round,pad=0.25", fc="#FEF3C7", ec=AMBER, lw=0.7))
ax.set_title("D. Dampak Kejutan Event (% GMV vs Baseline 28-Hari)", color=NAVY, fontsize=9.2)
ax.set_xlabel("Perubahan GMV Harian (%)")
ax.set_xlim(-68, 195)
ax.grid(True, axis="x", alpha=0.6)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

plt.tight_layout(pad=1.4)
plt.savefig(CHART_DIR / "chart2_stl_calendar.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 3: Multi-Model Horse-Race Backtesting (Holdout Weekly + WAPE Comparison)
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.3), dpi=300, gridspec_kw={"width_ratios": [1.35, 1.0]})

wk_ho = holdout_df.groupby("week_start", as_index=False).sum(numeric_only=True)
ax1.plot(wk_ho["week_start"], wk_ho["delivered_gmv"] / 1000.0, color=NAVY, lw=2.5, marker="o", ms=5.0, label="Aktual Holdout (11 Minggu)")
ax1.plot(wk_ho["week_start"], wk_ho["Holt-Winters ETS (Damped)"] / 1000.0, color=TEAL, lw=2.2, ls="-", marker="s", ms=4.2, label="Holt-Winters ETS Damped (Juara: 14,7% WAPE)")
ax1.plot(wk_ho["week_start"], wk_ho["Hybrid Ensemble (ETS+Ridge)"] / 1000.0, color=BLUE, lw=1.6, ls="--", label="Hybrid Ensemble ETS+Ridge (15,4% WAPE)")
ax1.plot(wk_ho["week_start"], wk_ho["SARIMAX + Exog"] / 1000.0, color=AMBER, lw=1.5, ls="-.", label="SARIMAX + Exog (16,1% WAPE)")
ax1.plot(wk_ho["week_start"], wk_ho["Seasonal Naive (DOW)"] / 1000.0, color=CRIMSON, lw=1.3, ls=":", label="Seasonal Naive DOW (18,1% WAPE)")

ax1.set_title("A. Aktual vs Prediksi GMV Mingguan (Holdout: 4 Jun - 19 Agu 2018)", color=NAVY, fontsize=9.3)
ax1.set_ylabel("Delivered GMV Mingguan (R$ Ribu)")
ax1.set_ylim(150, 395)
ax1.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=mdates.MO, interval=2))
ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
ax1.yaxis.set_major_formatter(mtick.FormatStrFormatter("R$ %.0f rb"))
ax1.grid(True, axis="y", alpha=0.6)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.legend(loc="upper left", fontsize=7.0, frameon=True, facecolor="white", edgecolor="#CBD5E1")

# Panel B: Grouped Bar WAPE Daily vs Weekly
m_merge = bt_daily[["Model", "WAPE"]].rename(columns={"WAPE": "WAPE_Daily"}).merge(
    bt_weekly[["Model", "WAPE"]].rename(columns={"WAPE": "WAPE_Weekly"}), on="Model"
).sort_values("WAPE_Weekly", ascending=False)

short_m = {
    "Holt-Winters ETS (Damped)": "ETS (Damped)",
    "Hybrid Ensemble (ETS+Ridge)": "Hybrid (ETS+Ridge)",
    "Ridge Regression (ML)": "Ridge ML",
    "SARIMAX + Exog": "SARIMAX + Exog",
    "HistGradientBoosting (ML)": "HistGB (ML)",
    "Seasonal Naive (DOW)": "Seasonal Naive",
}
y_pos = np.arange(len(m_merge))
h_bar = 0.36
b1 = ax2.barh(y_pos + h_bar/2, m_merge["WAPE_Daily"], height=h_bar, color=NAVY, alpha=0.88, label="WAPE Harian (%)")
b2 = ax2.barh(y_pos - h_bar/2, m_merge["WAPE_Weekly"], height=h_bar, color=TEAL, alpha=0.92, label="WAPE Mingguan (%)")
for bar in b1:
    w = bar.get_width()
    ax2.text(w + 0.35, bar.get_y() + bar.get_height()/2, f"{w:.1f}%", va="center", fontsize=7.1, color=NAVY, fontweight="bold")
for bar in b2:
    w = bar.get_width()
    ax2.text(w + 0.35, bar.get_y() + bar.get_height()/2, f"{w:.1f}%", va="center", fontsize=7.1, color=TEAL, fontweight="bold")

ax2.set_yticks(y_pos)
ax2.set_yticklabels([short_m[m] for m in m_merge["Model"]], fontsize=7.8, fontweight="bold")
ax2.set_title("B. Perbandingan Akurasi WAPE (%)", color=NAVY, fontsize=9.3)
ax2.set_xlabel("WAPE (%)")
ax2.set_xlim(0, 27.5)
ax2.grid(True, axis="x", alpha=0.6)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_ylim(-0.6, 6.35)
ax2.legend(loc="upper center", ncol=2, fontsize=7.1, frameon=True, facecolor="white", edgecolor="#CBD5E1")

plt.tight_layout(pad=1.2)
plt.savefig(CHART_DIR / "chart3_backtest_horserace.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 4: ML Feature Importance (Ridge Standardized Coefs) + ETS Residual Diagnostics
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.2), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})

top10 = ridge_imp.head(10).sort_values("std_coef")
feat_labels = {
    "is_black_friday": "Flag Black Friday",
    "log_t": "Tren Logaritmik (log_t)",
    "is_cyber_week": "Flag Cyber Week",
    "is_truckers_strike": "Flag Mogok Truk Mei '18",
    "lag_7": "Lag 7-Hari (y[t-7])",
    "is_late_dec_dip": "Flag Akhir Des (15-31)",
    "lag_14": "Lag 14-Hari (y[t-14])",
    "roll_mean_7": "Rolling Mean 7-Hari",
    "roll_mean_28": "Rolling Mean 28-Hari",
    "is_weekend": "Flag Akhir Pekan (Sab-Min)",
    "lag_28": "Lag 28-Hari",
}
cols_f = [CRIMSON if v < 0 else TEAL for v in top10["std_coef"]]
bars = ax1.barh([feat_labels.get(f, f) for f in top10["feature"]], top10["std_coef"] / 1000.0, color=cols_f, height=0.62)
ax1.axvline(0, color="#334155", lw=0.9)
for b, v in zip(bars, top10["std_coef"] / 1000.0):
    xp = v + 0.18 if v >= 0 else v - 0.18
    ha = "left" if v >= 0 else "right"
    ax1.text(xp, b.get_y() + b.get_height()/2, f"{v:+.2f} rb", va="center", ha=ha, fontsize=7.2, fontweight="bold", color=NAVY)
ax1.set_title("A. Top 10 Penggerak GMV Harian (Koefisien Standar Ridge ML)", color=NAVY, fontsize=9.2)
ax1.set_xlabel("Dampak per 1-SD Fitur (R$ Ribu)")
ax1.set_xlim(-3.7, 7.6)
ax1.grid(True, axis="x", alpha=0.6)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)

# Panel B: Residual Distribution of Best Model (Holt-Winters ETS Damped)
resid = (holdout_df["delivered_gmv"] - holdout_df["Holt-Winters ETS (Damped)"]) / 1000.0
ax2.hist(resid, bins=14, color=NAVY, alpha=0.78, edgecolor="white", density=True, label="Histogram Residual (n=77 hari)")
# Overlay normal curve
mu, sd = resid.mean(), resid.std(ddof=1)
x_grid = np.linspace(resid.min() - 3, resid.max() + 3, 200)
norm_pdf = (1.0 / (sd * np.sqrt(2 * np.pi))) * np.exp(-0.5 * ((x_grid - mu) / sd) ** 2)
ax2.plot(x_grid, norm_pdf, color=AMBER, lw=2.0, label="Kurva Normal Referensi")
ax2.axvline(0, color=CRIMSON, ls="--", lw=1.2, label="Error = 0 (Ideal)")
ax2.axvline(mu, color=TEAL, ls="-", lw=1.4, label=f"Mean = R$ {mu:.2f} rb")

ax2.text(
    0.97, 0.95,
    f"Diagnostik Holdout ETS:\nMean Error: -R$ 1,28 rb\nBias Total: +3,57%\nStd Dev: R$ 8,37 rb\nP10..P90: [-11,5 .. +9,9] rb",
    transform=ax2.transAxes, ha="right", va="top", fontsize=7.1, color=NAVY,
    bbox=dict(boxstyle="round,pad=0.35", fc="#F1F5F9", ec="#94A3B8", lw=0.8)
)
ax2.set_title("B. Distribusi Residual Holdout: ETS (Damped)", color=NAVY, fontsize=9.2)
ax2.set_xlabel("Residual = Aktual - Prediksi (R$ Ribu/Hari)")
ax2.set_ylabel("Densitas Probabilitas")
ax2.set_ylim(0, 0.072)
ax2.grid(True, axis="y", alpha=0.6)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.legend(loc="upper left", fontsize=6.9, frameon=True, facecolor="white", edgecolor="#CBD5E1")

plt.tight_layout(pad=1.2)
plt.savefig(CHART_DIR / "chart4_features_residuals.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 5: ABC-XYZ Category Matrix + Class A H1 2018 vs H2 2017 Growth
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.5), dpi=300, gridspec_kw={"width_ratios": [1.15, 1.0]})

abc_colors = {"A": TEAL, "B": AMBER, "C": SLATE}
for cls, lbl in [("A", "Kelas A (80% GMV, n=17)"), ("B", "Kelas B (15% GMV, n=16)"), ("C", "Kelas C (5% GMV, n=41)")]:
    sub = abc_df[abc_df["abc_class"] == cls]
    sizes = np.clip(sub["total_gmv"] / 9000.0, 18, 220)
    ax1.scatter(sub["cv_wk_gmv"], sub["total_gmv"] / 1000.0, s=sizes, c=abc_colors[cls], alpha=0.80, edgecolors="white", lw=0.7, label=lbl)

# Threshold lines
ax1.axvline(0.55, color=NAVY, ls="--", lw=0.9, alpha=0.7)
ax1.axvline(0.90, color=NAVY, ls="--", lw=0.9, alpha=0.7)
ax1.set_xscale("log")
ax1.set_yscale("log")
ax1.set_xlim(0.36, 3.6)
ax1.set_ylim(0.4, 4800)
ax1.set_xticks([0.4, 0.55, 0.9, 1.5, 2.5, 3.5])
ax1.get_xaxis().set_major_formatter(mtick.ScalarFormatter())
ax1.xaxis.set_minor_formatter(mtick.NullFormatter())
ax1.text(0.445, 2700, "X (Stabil)\nCV<=0,55", ha="center", fontsize=6.9, fontweight="bold", color=NAVY)
ax1.text(0.70, 2700, "Y (Sedang)\n0,55-0,90", ha="center", fontsize=6.9, fontweight="bold", color=NAVY)
ax1.text(1.85, 2700, "Z (Volatil / Intermiten)\nCV > 0,90", ha="center", fontsize=6.9, fontweight="bold", color=CRIMSON)

# Cleanly annotate key Class A categories using explicit (x_text, y_text) in log space
label_pos = {
    "health_beauty": (1.02, 1650),
    "watches_gifts": (1.05, 980),
    "computers_accessories": (1.05, 560),
    "toys": (1.08, 300),
    "bed_bath_table": (0.37, 1750),
    "sports_leisure": (0.37, 290),
    "furniture_decor": (0.37, 130),
}
for cat, (tx, ty) in label_pos.items():
    row = abc_df[abc_df["category"] == cat].iloc[0]
    x_v, y_v = row["cv_wk_gmv"], row["total_gmv"] / 1000.0
    ax1.annotate(
        f"{cat} ({row['abc_xyz']})",
        xy=(x_v, y_v),
        xytext=(tx, ty),
        fontsize=6.5, fontweight="bold", color=NAVY,
        arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.6)
    )

ax1.set_title("A. Matriks ABC-XYZ: GMV vs Volatilitas (74 Kategori)", color=NAVY, fontsize=9.0)
ax1.set_xlabel("Koefisien Variasi Mingguan (CV = Std / Mean)")
ax1.set_ylabel("Total Delivered GMV (R$ Ribu, Skala Log)")
ax1.grid(True, which="major", alpha=0.5)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.legend(loc="lower left", fontsize=6.9, frameon=True, facecolor="white", edgecolor="#CBD5E1")

# Panel B: Diverging growth H1 2018 vs H2 2017 for Top 12 Class A categories
ca_plot = pd.concat([
    abc_df[abc_df["abc_class"] == "A"].nlargest(8, "h1_18_vs_h2_17_pct"),
    abc_df[abc_df["abc_class"] == "A"].nsmallest(4, "h1_18_vs_h2_17_pct")
]).drop_duplicates("category").sort_values("h1_18_vs_h2_17_pct")

g_cols = [CRIMSON if v < 0 else (TEAL if v >= 50 else NAVY) for v in ca_plot["h1_18_vs_h2_17_pct"]]
bars = ax2.barh(ca_plot["category"], ca_plot["h1_18_vs_h2_17_pct"], color=g_cols, height=0.64)
ax2.axvline(0, color="#334155", lw=0.9)
for b, v in zip(bars, ca_plot["h1_18_vs_h2_17_pct"]):
    xp = v + 2.2 if v >= 0 else v - 2.2
    ha = "left" if v >= 0 else "right"
    ax2.text(xp, b.get_y() + b.get_height()/2, f"{v:+.1f}%", va="center", ha=ha, fontsize=7.0, fontweight="bold", color=NAVY)
ax2.set_title("B. Pertumbuhan Kelas A (H1 2018 vs H2 2017)", color=NAVY, fontsize=9.0)
ax2.set_xlabel("Pertumbuhan GMV (%)")
ax2.set_xlim(-58, 118)
ax2.grid(True, axis="x", alpha=0.6)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(pad=1.2)
plt.savefig(CHART_DIR / "chart5_abc_xyz_categories.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 6: 12-Week Forward Forecast (Sep-Nov 2018 + BF) & 3 Planning Scenarios
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.4), dpi=300, gridspec_kw={"width_ratios": [1.45, 1.0]})

# Historical 2018 weekly GMV
hist_2018 = weekly_ts[weekly_ts["week_start"] >= pd.Timestamp("2018-01-01")]
ax1.plot(hist_2018["week_start"], hist_2018["delivered_gmv"] / 1000.0, color=NAVY, lw=2.0, marker="o", ms=3.5, label="Aktual 2018 (Mingguan)")

# Forecast 14 weeks (2 bridge + 12 planning weeks)
ax1.fill_between(fc_wk["week_start"], fc_wk["lo_95"] / 1000.0, fc_wk["hi_95"] / 1000.0, color=TEAL, alpha=0.14, label="Interval Prediksi 95%")
ax1.fill_between(fc_wk["week_start"], fc_wk["lo_80"] / 1000.0, fc_wk["hi_80"] / 1000.0, color=TEAL, alpha=0.28, label="Interval Prediksi 80%")
ax1.plot(fc_wk["week_start"], fc_wk["base_gmv"] / 1000.0, color=TEAL, lw=2.3, marker="s", ms=4.0, label="Proyeksi Base Case (ETS + BF)")

# Highlight 12-week Sep-Nov planning window
ax1.axvline(pd.Timestamp("2018-09-03"), color=SLATE, ls="--", lw=1.0)
ax1.text(pd.Timestamp("2018-02-05"), 615, "Jendela 12-Minggu (Sep-Nov 2018)\nBase Case: R$ 3,50 jt (22.679 pesanan)", fontsize=7.1, fontweight="bold", color=NAVY,
         bbox=dict(boxstyle="round,pad=0.3", fc="#EFF6FF", ec=NAVY, lw=0.7))

# Annotate Black Friday 2018 Peak Week
bf_row = fc_wk[fc_wk["is_bf_week"]].iloc[0]
ax1.annotate(
    f"Pekan Black Friday 2018\nBase: R$ {bf_row['base_gmv']/1000:.1f} rb\n95% UB: R$ {bf_row['hi_95']/1000:.1f} rb",
    xy=(bf_row["week_start"], bf_row["base_gmv"] / 1000.0),
    xytext=(pd.Timestamp("2018-06-15"), 485),
    fontsize=7.3, fontweight="bold", color=AMBER,
    bbox=dict(boxstyle="round,pad=0.3", fc="#FEF3C7", ec=AMBER, lw=0.85),
    arrowprops=dict(arrowstyle="->", color=AMBER, lw=1.2, connectionstyle="arc3,rad=-0.12")
)

ax1.set_title("A. Proyeksi GMV Mingguan (Sep-Nov 2018 + Black Friday) & Interval 80%/95%", color=NAVY, fontsize=9.0)
ax1.set_ylabel("Delivered GMV Mingguan (R$ Ribu)")
ax1.set_ylim(100, 740)
ax1.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
ax1.xaxis.set_major_formatter(mdates.DateFormatter("%b %y"))
ax1.yaxis.set_major_formatter(mtick.FormatStrFormatter("R$ %.0f rb"))
ax1.grid(True, axis="y", alpha=0.6)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.legend(loc="lower left", fontsize=6.8, frameon=True, facecolor="white", edgecolor="#CBD5E1")

# Panel B: 3 Executive Planning Scenarios (Total 12w GMV + Peak Day Carrier Multiplier)
s_labels = ["Konservatif\n(-10%)", "Base Case\n(ETS+Kalender)", "Upside\n(Promo+Retensi)"]
s_gmv_m = scen_df["total_12w_gmv"].values / 1e6
s_bf_day = scen_df["bf_peak_day_orders"].values
s_mult = scen_df["carrier_peak_mult_vs_norm_day"].values
s_cols = [SLATE, TEAL, AMBER]

bars = ax2.bar(s_labels, s_gmv_m, color=s_cols, width=0.64, edgecolor="white")
for b, g, d_ord, m in zip(bars, s_gmv_m, s_bf_day, s_mult):
    ax2.text(b.get_x() + b.get_width()/2, g + 0.08, f"R$ {g:.2f} jt", ha="center", va="bottom", fontsize=8.0, fontweight="bold", color=NAVY)
    ax2.text(b.get_x() + b.get_width()/2, g * 0.48, f"Puncak BF:\n{d_ord:,}/hari\n({m:.2f}x norm)", ha="center", va="center", fontsize=6.6, fontweight="bold", color="white")

ax2.set_title("B. 3 Skenario 12-Minggu & Kapasitas Kurir Puncak", color=NAVY, fontsize=9.0)
ax2.set_ylabel("Total Proyeksi GMV 12-Minggu (R$ Juta)")
ax2.set_ylim(0, 4.55)
ax2.yaxis.set_major_formatter(mtick.FormatStrFormatter("R$ %.1f jt"))
ax2.grid(True, axis="y", alpha=0.6)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(pad=1.2)
plt.savefig(CHART_DIR / "chart6_forward_forecast_scenarios.png", dpi=300)
plt.close()

print("All 6 charts generated successfully at 300 DPI!")
for fn in sorted(os.listdir(CHART_DIR)):
    fp = os.path.join(CHART_DIR, fn)
    print(f"  {fn}: {os.path.getsize(fp)/1024:.1f} KB")
