import os
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns


# Global executive styling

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
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "axes.labelcolor": "#1E293B",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "xtick.color": "#334155",
    "ytick.color": "#334155",
    "grid.color": "#E2E8F0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.18,
})

NAVY = "#0F2942"
TEAL = "#0D9488"
AMBER = "#D97706"
CRIMSON = "#DC2626"
SLATE = "#475569"
LIGHT_TEAL = "#5EEAD4"
BLUE = "#2563EB"
SOFT_BG = "#F8FAFC"

# ==============================================================================
# CHART 1: Arsitektur Repeat Purchase & Kurva Pareto Konsentrasi CLV
# ==============================================================================
freq_df = pd.read_csv(OUT_DIR / "freq_tiers.csv")
pareto_df = pd.read_csv(OUT_DIR / "pareto_curve.csv")
with open(OUT_DIR / "01_audit_summary.json") as f:
    s1 = json.load(f)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), gridspec_kw={"width_ratios": [1.05, 1.0]})

# Left panel: Avg CLV by Frequency Tier + customer count & multiplier callout
tiers = ["1x\n(One-Time)", "2x\n(Repeat)", "3x\n(Loyal)", "4x+\n(VIP Repeat)"]
avg_clvs = freq_df["avg_clv"].values
cust_cnts = freq_df["customers"].values
colors1 = [SLATE, BLUE, TEAL, NAVY]

bars = ax1.bar(tiers, avg_clvs, color=colors1, width=0.56, edgecolor="none", zorder=3)
ax1.set_ylim(0, 960)
ax1.yaxis.grid(True, zorder=0)
ax1.set_axisbelow(True)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.set_ylabel("Rata-Rata CLV Historis (R$)")
ax1.set_title("A. Eskalasi CLV Historis per Tingkat Frekuensi", pad=12, color=NAVY)

base_clv = avg_clvs[0]
for bar, clv, cnt in zip(bars, avg_clvs, cust_cnts):
    mult = clv / base_clv
    ax1.text(
        bar.get_x() + bar.get_width() / 2,
        clv + 22,
        f"R$ {clv:,.0f}\n({mult:.2f}x)\nn={cnt:,}",
        ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=NAVY
    )

# Clean inset box for Same-Day vs True Repeat audit
audit_box = (
    "Audit Repeat Sejati (n=93.358):\n"
    "• Repeat Mentah: 3,00% (2.801)\n"
    "• Same-Day Split (≤24j): 810 (28,9%)\n"
    "• Repeat Sejati (>24j): 2,13% (1.991)"
)
ax1.text(
    0.03, 0.94, audit_box, transform=ax1.transAxes,
    fontsize=8.2, va="top", ha="left", color="#1E293B",
    bbox=dict(boxstyle="round,pad=0.45", facecolor="#FEF3C7", edgecolor=AMBER, linewidth=0.9)
)

# Right panel: Pareto Curve
x_p = np.concatenate([[0], pareto_df["cum_cust_pct"].values])
y_p = np.concatenate([[0], pareto_df["cum_gmv_pct"].values])

ax2.plot(x_p, y_p, color=NAVY, linewidth=2.5, label="Kurva Pareto Aktual Olist", zorder=4)
ax2.fill_between(x_p, y_p, x_p, color=TEAL, alpha=0.14, zorder=2)
ax2.plot([0, 100], [0, 100], color="#94A3B8", linestyle="--", linewidth=1.2, label="Distribusi Merata (45°)", zorder=3)

# Highlight Top 1%, 5%, 10%, 20%
cuts = [(1, 10.35, (14, 7)), (5, 26.80, (18, 23)), (10, 38.26, (25, 36)), (20, 53.54, (36, 51))]
for cx, cy, (tx, ty) in cuts:
    ax2.scatter([cx], [cy], color=CRIMSON if cx <= 5 else TEAL, s=42, zorder=5)
    ax2.annotate(
        f"Top {cx}% → {cy:.1f}% GMV",
        xy=(cx, cy), xytext=(tx, ty),
        fontsize=8.3, fontweight="bold", color=NAVY,
        arrowprops=dict(arrowstyle="->", color="#64748B", lw=0.8)
    )

ax2.set_xlim(0, 100)
ax2.set_ylim(0, 102)
ax2.xaxis.set_major_formatter(mtick.PercentFormatter())
ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
ax2.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_xlabel("Persentase Kumulatif Pelanggan (Diurutkan dari CLV Tertinggi)")
ax2.set_ylabel("Persentase Kumulatif GMV")
ax2.set_title("B. Kurva Pareto Konsentrasi GMV Pelanggan", pad=12, color=NAVY)
ax2.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="#CBD5E1", fontsize=8.3)

fig.suptitle("Arsitektur Retensi Pelanggan & Konsentrasi Nilai (Olist Delivered Orders)", fontsize=12.5, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart1_repeat_pareto.png")
plt.close()

# ==============================================================================
# CHART 2: Heatmap Retensi Kohort Bulanan & Kurva Akumulasi Revenue
# ==============================================================================
ret_piv = pd.read_csv(OUT_DIR / "cohort_retention_matrix.csv", index_col=0)
w_curve = pd.read_csv(OUT_DIR / "cohort_weighted_curve.csv")

# Keep Jan 2017 - Jul 2018 rows (19 cohorts) and columns M+1 .. M+12 (drop M+0=100% so color scale resolves 0-1.2%)
cols_m = [str(i) for i in range(1, 13) if str(i) in ret_piv.columns]
hm_data = ret_piv.loc["2017-01":"2018-07", cols_m].copy()
hm_data.columns = [f"M+{c}" for c in cols_m]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.2), gridspec_kw={"width_ratios": [1.35, 0.95]})

sns.heatmap(
    hm_data, ax=ax1, cmap="YlGnBu", vmin=0.0, vmax=1.0,
    annot=True, fmt=".2f", annot_kws={"size": 7.0},
    linewidths=0.4, linecolor="white",
    cbar_kws={"label": "Retensi Bulanan (%)", "shrink": 0.85}
)
ax1.set_title("A. Heatmap Retensi Kohort Bulanan (M+1 s.d. M+12, %)", pad=10, color=NAVY)
ax1.set_xlabel("Bulan Setelah Pesanan Pertama (Offset)")
ax1.set_ylabel("Kohort Akuisisi")
ax1.tick_params(axis="x", labelsize=8.0, rotation=0)
ax1.tick_params(axis="y", labelsize=8.0, rotation=0)

# Right panel: Weighted Retention (bars) + Cumulative Revenue per Acquired Customer (line)
months = w_curve["month_offset"].values[1:]  # M+1 .. M+12
w_ret = w_curve["weighted_retention_pct"].values[1:]
cum_rev = w_curve["cum_rev_per_cust"].values[1:]
m0_rev = w_curve["cum_rev_per_cust"].values[0]

ax2_b = ax2.bar(months, w_ret, color=TEAL, alpha=0.80, width=0.58, label="Retensi Tertimbang (%)", zorder=3)
ax2.set_ylim(0, 0.72)
ax2.set_xticks(months)
ax2.set_xticklabels([f"M+{m}" for m in months], fontsize=7.8)
ax2.set_ylabel("Retensi Bulanan Tertimbang (%)", color=TEAL, fontweight="bold")
ax2.set_xlabel("Bulan Setelah Akuisisi")
ax2.yaxis.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)

for m, r in zip(months, w_ret):
    if m in [1, 2, 3, 6, 10, 12]:
        ax2.text(m, r + 0.018, f"{r:.2f}%", ha="center", va="bottom", fontsize=7.5, fontweight="bold", color="#0F766E")

ax2_twin = ax2.twinx()
ax2_twin.plot(months, cum_rev, color=NAVY, marker="o", markersize=4.5, linewidth=2.2, label="Akumulasi Revenue/Pelanggan (R$)", zorder=5)
ax2_twin.set_ylim(161.5, 168.0)
ax2_twin.set_ylabel("Akumulasi Revenue / Pelanggan (R$)", color=NAVY, fontweight="bold")
ax2_twin.spines["top"].set_visible(False)

ax2_twin.annotate(
    f"M+0: R$ {m0_rev:.2f}\nM+12: R$ {cum_rev[-1]:.2f}\n(Multiplier 1,028x)",
    xy=(12, cum_rev[-1]), xytext=(6.2, 167.0),
    fontsize=8.0, fontweight="bold", color=NAVY,
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#EFF6FF", edgecolor=BLUE, lw=0.8),
    arrowprops=dict(arrowstyle="->", color=NAVY, lw=0.9)
)

ax2.set_title("B. Peluruhan Retensi & Akumulasi Revenue", pad=10, color=NAVY)
lines1, labels1 = ax2.get_legend_handles_labels()
lines2, labels2 = ax2_twin.get_legend_handles_labels()
ax2.legend(lines1 + lines2, labels1 + labels2, loc="lower right", fontsize=7.8, frameon=True, facecolor="white")

fig.suptitle("Analisis Kohort Bulanan: Retensi M+1–M+12 & Kurva Akumulasi Revenue per Pelanggan", fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart2_cohort_retention.png")
plt.close()

# ==============================================================================
# CHART 3: Inter-Purchase Time (IPT) & Golden Re-Engagement Window (SQL LAG)
# ==============================================================================
ipt_b = pd.read_csv(OUT_DIR / "ipt_buckets_o12.csv")
ipt_tr = pd.read_csv(OUT_DIR / "ipt_transitions.csv")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8), gridspec_kw={"width_ratios": [1.3, 0.85]})

# Left: Golden Window Buckets (All transitions, highlighting Same-Day in gray/amber vs True Repeat in teal/navy)
b_labels = ["≤1 Hari\n(Same-Day)", "2–7\nHari", "8–30\nHari", "31–60\nHari", "61–90\nHari", "91–180\nHari", ">180\nHari"]
b_counts = ipt_b["transitions"].values
b_colors = ["#94A3B8", TEAL, TEAL, TEAL, BLUE, NAVY, "#334155"]

bars = ax1.bar(b_labels, b_counts, color=b_colors, width=0.60, zorder=3)
ax1.set_ylim(0, 1060)
ax1.yaxis.grid(True, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.set_ylabel("Jumlah Transisi Order #1 → #2")
ax1.set_title("A. Distribusi Jarak Waktu Order #1 → #2 & Jendela Emas CRM", pad=12, color=NAVY)

for i, (bar, cnt, pct_all) in enumerate(zip(bars, b_counts, ipt_b["pct_all_repeats"].values)):
    y_off = cnt - 82 if i == 3 else cnt + 18; t_col = "white" if i == 3 else NAVY; ax1.text(bar.get_x() + bar.get_width() / 2, y_off, f"{cnt:,}\n({pct_all:.1f}%)", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=t_col)

# Overlay cumulative % of TRUE repeats (>24h) on right axis for indices 1..6
ax1_t = ax1.twinx()
x_idx = np.arange(1, 7)
cum_true = ipt_b["cum_pct_true_repeats"].values[1:]
ax1_t.plot(x_idx, cum_true, color=CRIMSON, marker="o", linewidth=2.2, markersize=5, label="Kumulatif Repeat Sejati (>24j)", zorder=5)
ax1_t.set_ylim(-8, 112)
ax1_t.yaxis.set_major_formatter(mtick.PercentFormatter())
ax1_t.set_ylabel("Kumulatif Repeat Sejati >24j (%)", color=CRIMSON, fontweight="bold")
ax1_t.spines["top"].set_visible(False)

ax1_t.annotate("54,1% di ≤90 Hari\n(Golden Window)", xy=(4, 54.11), xytext=(2.4, 78),
               fontsize=8.0, fontweight="bold", color=CRIMSON,
               bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF2F2", edgecolor=CRIMSON, lw=0.8),
               arrowprops=dict(arrowstyle="->", color=CRIMSON, lw=0.9))
ax1_t.annotate("75,1% di ≤180 Hari", xy=(5, 75.11), xytext=(3.8, 96),
               fontsize=8.0, fontweight="bold", color=CRIMSON,
               arrowprops=dict(arrowstyle="->", color=CRIMSON, lw=0.8))

# Right: IPT Acceleration Order 1->2 vs Order 2->3 (True Repeat >24h)
o12_true = ipt_tr[(ipt_tr["order_seq"] == 2) & (ipt_tr["ipt_days"] > 1.0)]["ipt_days"].values
o23_true = ipt_tr[(ipt_tr["order_seq"] == 3) & (ipt_tr["ipt_days"] > 1.0)]["ipt_days"].values

bp = ax2.boxplot(
    [o12_true, o23_true],
    tick_labels=["Order #1 → #2\n(n=1.948)", "Order #2 → #3\n(n=172)"],
    widths=0.45, patch_artist=True, showfliers=False,
    medianprops=dict(color=CRIMSON, linewidth=2.2),
    boxprops=dict(facecolor="#E0F2FE", edgecolor=NAVY, linewidth=1.2),
    whiskerprops=dict(color=NAVY, linewidth=1.1),
    capprops=dict(color=NAVY, linewidth=1.1),
)
ax2.yaxis.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_ylim(0, 360)
ax2.set_ylabel("Jarak Antar Pembelian (Hari, >24 Jam)")
ax2.set_title("B. Akselerasi Ritme Repeat (SQL LAG)", pad=12, color=NAVY)

med1, med2 = np.median(o12_true), np.median(o23_true)
ax2.text(1, med1 + 10, f"Median:\n{med1:.1f} hari", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=CRIMSON)
ax2.text(2, med2 + 10, f"Median:\n{med2:.1f} hari\n(-28,3%)", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=TEAL)

fig.suptitle("Analisis Inter-Purchase Time (IPT): Jendela Emas Re-Engagement & Akselerasi Loyalitas", fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart3_ipt_golden_window.png")
plt.close()

# ==============================================================================
# CHART 4: Peta Segmentasi RFM (Ukuran, Kontribusi GMV, & Profil CX)
# ==============================================================================
rfm_seg = pd.read_csv(OUT_DIR / "rfm_segments.csv")
short_names = [
    "Champions &\nLoyal Repeat",
    "Potential Loyalists\n(2x Repeat)",
    "High-Value\nOne-Timers (Whales)",
    "Recent One-Timers\n(≤120 Hari)",
    "At-Risk One-Timers\n(121–300 Hari)",
    "Hibernating / Lost\n(>300 Hari)",
]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"width_ratios": [1.15, 1.0]})

y_pos = np.arange(len(short_names))
h = 0.36
ax1.barh(y_pos - h/2, rfm_seg["cust_pct"], height=h, color="#94A3B8", label="% Pelanggan", zorder=3)
ax1.barh(y_pos + h/2, rfm_seg["gmv_pct"], height=h, color=NAVY, label="% Kontribusi GMV", zorder=3)
ax1.set_yticks(y_pos)
ax1.set_yticklabels(short_names, fontsize=8.4)
ax1.invert_yaxis()
ax1.set_xlim(0, 46)
ax1.xaxis.grid(True, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.set_xlabel("Persentase dari Total Basis (%)")
ax1.set_title("A. Pangsa Pelanggan vs Kontribusi GMV per Segmen", pad=10, color=NAVY)
ax1.legend(loc="lower right", fontsize=8.3, frameon=True, facecolor="white")

for i, (cp, gp, clv) in enumerate(zip(rfm_seg["cust_pct"], rfm_seg["gmv_pct"], rfm_seg["avg_clv"])):
    ax1.text(cp + 0.6, i - h/2, f"{cp:.1f}%", va="center", fontsize=7.6, color="#475569", fontweight="bold")
    ax1.text(gp + 0.6, i + h/2, f"{gp:.1f}% (CLV R${clv:.0f})", va="center", fontsize=7.6, color=NAVY, fontweight="bold")

# Right panel: Late Delivery Rate (%) vs Avg Review Score per RFM Segment
ax2.barh(y_pos, rfm_seg["late_rate_pct"], height=0.52, color=[TEAL, TEAL, AMBER, BLUE, CRIMSON, "#64748B"], alpha=0.85, zorder=3)
ax2.set_yticks(y_pos)
ax2.set_yticklabels([""] * len(short_names))
ax2.invert_yaxis()
ax2.set_xlim(0, 15.5)
ax2.xaxis.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_xlabel("Tingkat Keterlambatan Pengiriman (%)")
ax2.set_title("B. Risiko Keterlambatan & Skor Review per Segmen", pad=10, color=NAVY)

for i, (lr, rev) in enumerate(zip(rfm_seg["late_rate_pct"], rfm_seg["avg_review"])):
    ax2.text(lr + 0.25, i, f"{lr:.1f}% terlambat  |  ★ {rev:.2f}", va="center", fontsize=8.1, fontweight="bold", color=NAVY)

fig.suptitle("Segmentasi RFM Pelanggan Olist: Konsentrasi Nilai pada Whales & Profil Pengalaman CX", fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart4_rfm_segmentation.png")
plt.close()

# ==============================================================================
# CHART 5: Category Stickiness (Same vs Cross-Cat) & Logit Odds Ratios
# ==============================================================================
cat_df = pd.read_csv(OUT_DIR / "category_stickiness.csv").head(10).copy()
or_df = pd.read_csv(OUT_DIR / "logit_odds_ratios.csv")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.8, 5.2), gridspec_kw={"width_ratios": [1.1, 1.0]})

# Left: Top 10 Sticky Categories split into Same-Cat vs Cross-Cat contribution
# Normalize same + cross visually to true_repeat_gt24h_pct
tot_s_c = cat_df["same_cat_share_pct"] + cat_df["cross_cat_share_pct"]
same_part = cat_df["true_repeat_gt24h_pct"] * (cat_df["same_cat_share_pct"] / tot_s_c)
cross_part = cat_df["true_repeat_gt24h_pct"] - same_part

y_c = np.arange(len(cat_df))
cat_labels = [c.replace("_", " ").title() for c in cat_df["first_category"]]

ax1.barh(y_c, same_part, color=NAVY, height=0.60, label="Repeat Kategori Sama", zorder=3)
ax1.barh(y_c, cross_part, left=same_part, color=TEAL, height=0.60, label="Repeat Lintas Kategori (Cross-Sell)", zorder=3)
ax1.set_yticks(y_c)
ax1.set_yticklabels(cat_labels, fontsize=8.3)
ax1.invert_yaxis()
ax1.set_xlim(0, 6.6)
ax1.xaxis.grid(True, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.set_xlabel("True Repeat Rate >24 Jam pada Kohort ≥180 Hari (%)")
ax1.set_title("A. Top 10 Kategori Sticky (Same-Cat vs Cross-Cat)", pad=10, color=NAVY)
ax1.legend(loc="upper center", bbox_to_anchor=(0.48, -0.14), ncol=2, fontsize=8.0, frameon=True, facecolor="white")

for i, (tr, sc) in enumerate(zip(cat_df["true_repeat_gt24h_pct"], cat_df["same_cat_share_pct"])):
    ax1.text(tr + 0.08, i, f"{tr:.2f}% ({sc:.0f}% sama)", va="center", fontsize=7.6, fontweight="bold", color=NAVY)

# Right: Forest Plot of Logistic Regression Odds Ratios (95% CI)
feat_map = {
    "cat_fashion_bags": "Kat: Fashion Bags",
    "cat_pet_shop": "Kat: Pet Shop",
    "cat_furniture": "Kat: Furniture Decor",
    "cat_bed_bath": "Kat: Bed Bath Table",
    "cat_sports": "Kat: Sports Leisure",
    "is_voucher": "Bayar: Voucher",
    "is_sp": "Domisili: São Paulo",
    "cat_health": "Kat: Health Beauty",
    "log_first_gmv": "Log(GMV Order #1)",
    "is_boleto": "Bayar: Boleto",
    "first_is_late": "Order #1 Terlambat",
    "mid_review_3": "Review #1: 3 Bintang",
    "low_review_1_2": "Review #1: 1–2 Bintang",
}
or_sub = or_df[or_df["feature"].isin(feat_map.keys())].copy()
or_sub["label"] = or_sub["feature"].map(feat_map)
or_sub = or_sub.sort_values("odds_ratio", ascending=False).reset_index(drop=True)

y_o = np.arange(len(or_sub))
ax2.axvline(1.0, color="#64748B", linestyle="--", linewidth=1.2, zorder=2)

for i, row in or_sub.iterrows():
    sig = row["p_value"] < 0.05
    if row["odds_ratio"] > 1.0:
        col = TEAL if sig else "#94A3B8"
    else:
        col = CRIMSON if sig else "#94A3B8"
    ax2.plot([row["ci_low"], row["ci_high"]], [i, i], color=col, linewidth=2.0, zorder=3)
    ax2.scatter([row["odds_ratio"]], [i], color=col, s=44, zorder=4)
    star = "*" if row["p_value"] < 0.05 else ""
    ax2.text(row["ci_high"] + 0.05, i, f"{row['odds_ratio']:.2f}x{star}", va="center", fontsize=7.8, fontweight="bold" if sig else "normal", color=col if sig else "#475569")

ax2.set_yticks(y_o)
ax2.set_yticklabels(or_sub["label"], fontsize=8.2)
ax2.invert_yaxis()
ax2.set_xlim(0.50, 3.10)
ax2.xaxis.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_xlabel("Odds Ratio Repeat Order >24 Jam (95% CI, *p < 0,05)")
ax2.set_title("B. Pemicu & Penghambat Repeat (Regresi Logistik)", pad=10, color=NAVY)

fig.suptitle("Pemicu Repeat Purchase pada Kohort Right-Censored (≥180 Hari, n=55.496)", fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart5_repeat_drivers.png")
plt.close()

# ==============================================================================
# CHART 6: Predictive 12-Month CLV (BG/NBD + Gamma-Gamma) & What-If Simulation
# ==============================================================================
clv_seg = pd.read_csv(OUT_DIR / "clv_12m_by_segment.csv")
sim_df = pd.read_csv(OUT_DIR / "whatif_simulations.csv")

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.0), gridspec_kw={"width_ratios": [1.0, 1.15]})

# Left: Forward 12M CLV per customer (bars) & Total Segment 12M GMV (annotations)
seg_short = [
    "Champions &\nLoyal",
    "Potential\nLoyalists",
    "Whales\n(1x High)",
    "Recent\n(≤120d)",
    "At-Risk\n(121–300d)",
    "Hibernating\n(>300d)",
]
y_s = np.arange(len(seg_short))
cols_s = [NAVY, BLUE, AMBER, TEAL, "#64748B", "#94A3B8"]
ax1.barh(y_s, clv_seg["pred_clv_12m"], color=cols_s, height=0.56, zorder=3)
ax1.set_yticks(y_s)
ax1.set_yticklabels(seg_short, fontsize=8.3)
ax1.invert_yaxis()
ax1.set_xlim(0, 34)
ax1.xaxis.grid(True, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
ax1.set_xlabel("Prediksi Forward CLV 12 Bulan / Pelanggan (R$)")
ax1.set_title("A. Prediksi CLV 12 Bulan (BG/NBD + Gamma-Gamma)", pad=10, color=NAVY)

for i, (pc, tot) in enumerate(zip(clv_seg["pred_clv_12m"], clv_seg["total_pred_gmv_12m"])):
    ax1.text(pc + 0.45, i, f"R$ {pc:.2f}  (Total R$ {tot/1000:.1f}K)", va="center", fontsize=7.9, fontweight="bold", color=NAVY, parse_math=False)

# Holdout badge
ax1.text(
    0.97, 0.06, "Validasi Holdout 26 Minggu:\nPrediksi 732,2 vs Aktual 700\nError: +4,61% (Sangat Akurat)",
    transform=ax1.transAxes, ha="right", va="bottom", fontsize=7.7, color=NAVY,
    bbox=dict(boxstyle="round,pad=0.35", facecolor="#ECFDF5", edgecolor=TEAL, lw=0.8)
)

# Right: What-If Simulation Incremental GMV (R$) & Break-Even Voucher (CM 20%)
sim_labels = [
    "Skenario B:\nProteksi SLA & CX #1",
    "Skenario C:\nCross-Sell 6 Kat. Sticky",
    "Skenario A1:\nGolden Window (+2 pp)",
    "Program Terpadu:\nA1 + B + C (75% Net)",
    "Skenario A2:\nGolden Window (+3 pp)",
]
# Reorder sim_df nicely by incremental GMV ascending
sim_ord = sim_df.sort_values("incremental_gmv", ascending=True).reset_index(drop=True)
y_sim = np.arange(len(sim_ord))
sim_cols = [SLATE, BLUE, TEAL, NAVY, AMBER]

ax2.barh(y_sim, sim_ord["incremental_gmv"] / 1000.0, color=sim_cols, height=0.56, zorder=3)
ax2.set_yticks(y_sim)
ax2.set_yticklabels(sim_labels, fontsize=8.2)
ax2.set_xlim(0, 255)
ax2.xaxis.grid(True, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)
ax2.set_xlabel("Tambahan GMV Tahunan (Ribu R$)")
ax2.set_title("B. Simulasi What-If: Tambahan GMV & Break-Even Voucher", pad=10, color=NAVY)

for i, row in sim_ord.iterrows():
    gmv_k = row["incremental_gmv"] / 1000.0
    ords = int(row["incremental_orders"])
    be = row["breakeven_cac_cm20"]
    ax2.text(gmv_k + 3.0, i, f"+R$ {gmv_k:.1f}K (+{ords:,} ord)\nBE Voucher: R$ {be:.1f}", va="center", fontsize=7.6, fontweight="bold", color=NAVY, parse_math=False)

fig.suptitle("Pemodelan CLV Probabilistik 12 Bulan & Simulasi Dampak Finansial Intervensi Retensi", fontsize=12.2, fontweight="bold", color=NAVY, y=1.02)
plt.tight_layout()
plt.savefig(CHART_DIR / "chart6_clv_simulation.png")
plt.close()

print("All 6 charts generated successfully in", CHART_DIR)
