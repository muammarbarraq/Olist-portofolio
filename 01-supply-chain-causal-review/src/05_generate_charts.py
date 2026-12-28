import json
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

with open(OUT_DIR / "01_leadtime_results.json") as f:
    r1 = json.load(f)
with open(OUT_DIR / "02_corridors_results.json") as f:
    r2 = json.load(f)
with open(OUT_DIR / "03_causal_results.json") as f:
    r3 = json.load(f)
with open(OUT_DIR / "04_simulation_results.json") as f:
    r4 = json.load(f)

NAVY = "#1B365D"
BLUE = "#2B6CB0"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
CORAL = "#EA580C"
SLATE = "#475569"
GRID = "#E2E8F0"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
    "axes.facecolor": "white",
    "figure.facecolor": "white",
    "grid.color": GRID,
    "grid.linestyle": "--",
    "grid.linewidth": 0.6,
})

# ==============================================================================
# CHART 1: End-to-End Lead Time Decomposition (Clean Top Legend, Zero Overlap)
# ==============================================================================
fig, ax = plt.subplots(figsize=(9.6, 4.9), dpi=300)

ov = r1["overall"]
grp_map = {g["delivery_group"]: g for g in r1["leadtime_by_group"]}
ont = grp_map["Tepat Waktu (On-Time)"]
lat = grp_map["Terlambat (Late)"]

categories = [
    f"Keseluruhan\n(n = {int(ov['n_clean']):,})",
    f"Tepat Waktu\n(n = {int(ont['orders']):,} | 91,8%)",
    f"Terlambat\n(n = {int(lat['orders']):,} | 8,2%)",
]
s1 = np.array([ov["mean_s1"], ont["mean_s1_approval"], lat["mean_s1_approval"]])
s2 = np.array([ov["mean_s2"], ont["mean_s2_seller"], lat["mean_s2_seller"]])
s3 = np.array([ov["mean_s3"], ont["mean_s3_carrier"], lat["mean_s3_carrier"]])
prom = np.array([ov["mean_prom"], ont["mean_promised_lead"], lat["mean_promised_lead"]])
tot = s1 + s2 + s3

y = np.arange(len(categories))
h = 0.46

ax.barh(y, s1, height=h, color=SLATE, label="Tahap 1: Approval")
ax.barh(y, s2, left=s1, height=h, color=AMBER, label="Tahap 2: Seller Handoff")
ax.barh(y, s3, left=s1 + s2, height=h, color=BLUE, label="Tahap 3: Transit Kurir (Last-Mile)")

for i, p_val in enumerate(prom):
    ax.plot([p_val, p_val], [i - 0.30, i + 0.30], color=RED, lw=2.3, ls="--", zorder=5)
    if i < 2:
        ax.text(p_val + 0.45, i, f"Janji: {p_val:.1f}h", color=RED, fontsize=8.5, fontweight="bold", ha="left", va="center")
    else:
        ax.text(p_val - 0.45, i + 0.35, f"Janji: {p_val:.1f}h", color=RED, fontsize=8.5, fontweight="bold", ha="right", va="top")

for i in range(len(categories)):
    if s2[i] >= 2.2:
        ax.text(s1[i] + s2[i]/2, i, f"{s2[i]:.2f}h", ha="center", va="center", color="white", fontsize=8.3, fontweight="bold")
    ax.text(s1[i] + s2[i] + s3[i]/2, i, f"{s3[i]:.2f}h ({100*s3[i]/tot[i]:.0f}%)", ha="center", va="center", color="white", fontsize=8.6, fontweight="bold")
    ax.text(tot[i] + 0.5, i, f"Total: {tot[i]:.2f} hari", ha="left", va="center", color=NAVY, fontsize=9.0, fontweight="bold")

ax.set_yticks(y)
ax.set_yticklabels(categories, fontsize=9.2, fontweight="bold", color=NAVY)
ax.invert_yaxis()
ax.set_xlim(0, 39.8)
ax.set_ylim(2.55, -0.55)
ax.set_xlabel("Rata-Rata Durasi (Hari)", fontsize=9.3, fontweight="bold", color=SLATE)
ax.set_title("Dekomposisi Lead Time End-to-End: Pesanan Tepat Waktu vs Terlambat", fontsize=11.8, fontweight="bold", color=NAVY, pad=30)
ax.grid(axis="x", alpha=0.6)
ax.spines["top"].set_visible(False)
ax.spines["right"].set_visible(False)

handles, labels = ax.get_legend_handles_labels()
handles.append(plt.Line2D([0], [0], color=RED, lw=2.3, ls="--"))
labels.append("Estimasi Janji (Promised)")
ax.legend(handles=handles, labels=labels, loc="upper center", bbox_to_anchor=(0.5, 1.13),
          ncol=4, frameon=False, fontsize=8.3, handlelength=1.8, columnspacing=1.2)

plt.tight_layout()
plt.savefig(CHART_DIR / "chart1_leadtime_decomp.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 2: Root-Cause of Late Deliveries (Nudged Callout Box)
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.8, 4.3), dpi=300, gridspec_kw={"width_ratios": [1.0, 1.18]})

bars_x = ["Seller Patuh SLA\n(<= shipping_limit)\nn = 86.394", "Seller Langgar SLA\n(> shipping_limit)\nn = 8.688"]
bars_y = [ov["late_rate_given_no_breach"], ov["late_rate_given_breach"]]
rects = ax1.bar(bars_x, bars_y, width=0.48, color=[TEAL, RED], zorder=3)
for rect, val in zip(rects, bars_y):
    ax1.text(rect.get_x() + rect.get_width()/2, val + 0.8, f"{val:.2f}%", ha="center", va="bottom", fontsize=11, fontweight="bold", color=NAVY)
ax1.annotate("Risiko terlambat\nmelonjak 3,73x!", xy=(0.75, 22.8), xytext=(-0.18, 20.5),
             arrowprops=dict(arrowstyle="->", color=RED, lw=1.6),
             fontsize=8.8, fontweight="bold", color=RED,
             bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEF2F2", edgecolor=RED, lw=0.8))
ax1.set_ylim(0, 30)
ax1.set_xlim(-0.55, 1.55)
ax1.set_ylabel("Tingkat Keterlambatan (%)", fontsize=9.2, fontweight="bold", color=SLATE)
ax1.set_title("A. Efek Pelanggaran SLA Seller ke Late Rate", fontsize=10.3, fontweight="bold", color=NAVY, pad=10)
ax1.grid(axis="y", alpha=0.6, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)

late_tot = int(ov["late_orders"])
pure_carrier = late_tot - int(ov["late_caused_purely_by_seller"]) - int(ov["late_caused_by_both"])
both_cause = int(ov["late_caused_by_both"])
pure_seller = int(ov["late_caused_purely_by_seller"])

rc_labels = [
    "Murni Keterlambatan Kurir\n(Seller patuh SLA)",
    "Kombinasi Seller & Kurir\n(Breach + transit lambat)",
    "Murni Pelanggaran Seller\n(Tepat waktu jika patuh SLA)"
]
rc_vals = [pure_carrier, both_cause, pure_seller]
rc_pcts = [100 * v / late_tot for v in rc_vals]
y2 = np.arange(len(rc_labels))
ax2.barh(y2, rc_pcts, height=0.50, color=[BLUE, CORAL, AMBER], zorder=3)
for i, (cnt, pct) in enumerate(zip(rc_vals, rc_pcts)):
    ax2.text(pct + 1.4, i, f"{pct:.1f}%  ({cnt:,} pesanan)", va="center", ha="left", fontsize=8.8, fontweight="bold", color=NAVY)
ax2.set_yticks(y2)
ax2.set_yticklabels(rc_labels, fontsize=8.6, fontweight="bold", color=NAVY)
ax2.invert_yaxis()
ax2.set_xlim(0, 104)
ax2.set_xlabel("Porsi dari Total 7.792 Pesanan Terlambat (%)", fontsize=8.8, fontweight="bold", color=SLATE)
ax2.set_title("B. Dekomposisi Akar Masalah Pesanan Terlambat", fontsize=10.3, fontweight="bold", color=NAVY, pad=10)
ax2.grid(axis="x", alpha=0.6, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(w_pad=2.0)
plt.savefig(CHART_DIR / "chart2_rootcause_late.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 3: Inter-State vs Intra-State Logistics Corridors (Clean Non-Overlap Scatter)
# ==============================================================================
cor_df = pd.DataFrame(r2["top_corridors_ge500"])
top12 = cor_df.head(12).copy()
bench = cor_df[cor_df["corridor"].isin(["SP->SP", "RJ->RJ"])].copy()
plot_df = pd.concat([top12, bench], ignore_index=True).drop_duplicates(subset=["corridor"])

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.3, 5.2), dpi=300, gridspec_kw={"width_ratios": [1.1, 1.0]})

y3 = np.arange(len(plot_df))
bar_colors = [
    RED if row["corridor"] == "SP->RJ" else (TEAL if row["lane_type"] == "Intra-State" else BLUE)
    for _, row in plot_df.iterrows()
]
ax1.barh(y3, plot_df["late_rate_pct"], height=0.64, color=bar_colors, zorder=3)
for i, row in plot_df.iterrows():
    lbl = f"{row['late_rate_pct']:.1f}%  ({int(row['med_km']):,} km | {int(row['orders']):,} ord)"
    ax1.text(row["late_rate_pct"] + 0.35, i, lbl, va="center", ha="left", fontsize=7.5, fontweight="bold", color=NAVY)

ax1.set_yticks(y3)
ax1.set_yticklabels(plot_df["corridor"], fontsize=8.4, fontweight="bold", color=NAVY)
ax1.invert_yaxis()
ax1.set_xlim(0, 28.0)
ax1.set_xlabel("Tingkat Keterlambatan (%)", fontsize=9, fontweight="bold", color=SLATE)
ax1.set_title("A. Koridor Terburuk (>=500 Pesanan) vs Benchmark", fontsize=10.1, fontweight="bold", color=NAVY, pad=10)
ax1.grid(axis="x", alpha=0.6, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)
legend_p = [
    Patch(facecolor=RED, label="Anomali #1 (SP->RJ)"),
    Patch(facecolor=BLUE, label="Inter-State"),
    Patch(facecolor=TEAL, label="Intra-State Benchmark"),
]
ax1.legend(handles=legend_p, loc="lower right", fontsize=7.5, frameon=True, facecolor="white", edgecolor=GRID)

sc = ax2.scatter(
    cor_df["med_km"], cor_df["late_rate_pct"],
    s=np.sqrt(cor_df["orders"]) * 3.6,
    c=cor_df["freight_ratio_pct"], cmap="YlOrRd",
    alpha=0.85, edgecolors=NAVY, linewidths=0.8, zorder=4
)
cbar = plt.colorbar(sc, ax=ax2, pad=0.02, shrink=0.88)
cbar.set_label("Rasio Ongkir / Harga (%)", fontsize=8.2, fontweight="bold", color=SLATE)
cbar.ax.tick_params(labelsize=7.8)

annot_map = {
    "SP->RJ": (20, 4),
    "SP->CE": (-52, 6),
    "SP->BA": (-35, 11),
    "SP->PA": (-52, -16),
    "SP->ES": (14, 5),
    "SP->SP": (-16, -28),
    "SP->MG": (28, -4),
    "SP->PE": (-48, -14),
    "RJ->RJ": (-8, 22),
}
for _, row in cor_df.iterrows():
    c_name = row["corridor"]
    if c_name in annot_map:
        dx, dy = annot_map[c_name]
        ax2.annotate(
            c_name, (row["med_km"], row["late_rate_pct"]),
            xytext=(dx, dy), textcoords="offset points",
            fontsize=7.8, fontweight="bold",
            color=RED if c_name == "SP->RJ" else (TEAL if c_name in ["SP->SP", "RJ->RJ"] else NAVY),
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.8)
        )

ax2.set_xlabel("Jarak Median Haversine (km)", fontsize=9, fontweight="bold", color=SLATE)
ax2.set_ylabel("Tingkat Keterlambatan (%)", fontsize=9, fontweight="bold", color=SLATE)
ax2.set_title("B. Jarak vs Keterlambatan (Ukuran = Volume)", fontsize=10.1, fontweight="bold", color=NAVY, pad=10)
ax2.set_xlim(-180, 2750)
ax2.set_ylim(0, 18.2)
ax2.grid(True, alpha=0.6, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(w_pad=1.8)
plt.savefig(CHART_DIR / "chart3_corridor_matrix.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 4: Causal Delay Cliff (Top Legend, Clean Labels, Zero Overlap)
# ==============================================================================
b_raw = pd.DataFrame(r3["buckets_raw"])
b_ctrl = pd.DataFrame(r3["buckets_controlled"])
bm = b_raw.merge(b_ctrl, on="delay_bucket")

short_labels = [
    "Early\n>10h", "Early\n4-10h", "Early\n1-3h", "On-Time\n(0h)",
    "Late\n1-2h", "Late\n3-5h", "Late\n6-10h", "Late\n11-20h", "Late\n>20h"
]
x = np.arange(len(short_labels))

fig, ax1 = plt.subplots(figsize=(9.8, 5.0), dpi=300)
ax2 = ax1.twinx()

ax1.axvspan(4.5, 6.5, color="#FEE2E2", alpha=0.55, zorder=0)
ax1.axvline(3.5, color=SLATE, ls=":", lw=1.4, zorder=1)
ax1.text(3.38, 4.92, "Batas Janji (Hari 0)", fontsize=8.3, fontweight="bold", color=SLATE, ha="right")
ax1.text(5.5, 4.92, "THE DAY-3 CLIFF", fontsize=8.8, fontweight="bold", color=RED, ha="center")

bar_cols = ["#CBD5E1"]*4 + ["#FCA5A5", "#F87171", "#EF4444", "#DC2626", "#991B1B"]
ax2.bar(x, bm["pct_1star"], width=0.52, color=bar_cols, alpha=0.68, label="Probabilitas Bintang 1 (%)", zorder=2)
for xi, p1 in zip(x, bm["pct_1star"]):
    if xi == 5:
        # Place inside bar cleanly so it never collides with 2.80* line dot
        ax2.text(xi, p1 - 5.5, f"{p1:.1f}%", ha="center", va="top", fontsize=7.8, fontweight="bold", color="#7F1D1D")
    else:
        ax2.text(xi, p1 + 1.8, f"{p1:.1f}%", ha="center", va="bottom", fontsize=7.6, fontweight="bold", color="#7F1D1D")

ax1.plot(x, bm["avg_review"], marker="o", ms=6.8, lw=2.5, color=NAVY, label="Skor Review Aktual (Rata-Rata)", zorder=5)
ax1.plot(x, bm["adj_score"], marker="s", ms=5.2, lw=1.8, ls="--", color=TEAL, label="Skor Review Terkontrol (OLS + FE)", zorder=6)

for xi, sc_val in zip(x, bm["avg_review"]):
    y_off = 0.16 if xi != 5 else 0.22
    ax1.text(xi, sc_val + y_off, f"{sc_val:.2f}★", ha="center", va="bottom", fontsize=8.2, fontweight="bold", color=NAVY)

ax1.set_xticks(x)
ax1.set_xticklabels(short_labels, fontsize=8.4, fontweight="bold", color=NAVY)
ax1.set_ylim(1.0, 5.25)
ax2.set_ylim(0, 92)
ax1.set_ylabel("Skor Review Rata-Rata (1–5 Bintang)", fontsize=9.2, fontweight="bold", color=NAVY)
ax2.set_ylabel("Probabilitas Ulasan Bintang 1 (%)", fontsize=9.2, fontweight="bold", color=RED)
ax1.set_title("Kurva Efek Kausal Keterlambatan: Skor Review & Lonjakan Bintang 1 (n = 94.443)", fontsize=11.3, fontweight="bold", color=NAVY, pad=28)
ax1.grid(axis="y", alpha=0.5, zorder=0)
ax1.spines["top"].set_visible(False)
ax2.spines["top"].set_visible(False)

h1, l1 = ax1.get_legend_handles_labels()
h2, l2 = ax2.get_legend_handles_labels()
ax1.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, 1.11),
           ncol=3, frameon=False, fontsize=8.3, columnspacing=1.4)

plt.tight_layout()
plt.savefig(CHART_DIR / "chart4_causal_cliff.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 5: Causal Regression Decomposition (Fixed Right Margin & Clean Titles)
# ==============================================================================
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.5), dpi=300, gridspec_kw={"width_ratios": [1.18, 1.0]})

m1a = r3["model_1a_ols"]["coefs"]
ate = r3["total_ate_controlled"]
att = r3["stratified_matching_att"]
ont_sub = r3["ontime_only_actual_vs_buffer"]

eff_labels = [
    "Total Efek Terlambat\n(OLS Terkontrol)",
    "Total Efek Terlambat\n(Stratified Matching ATT)",
    "Penalti Murni Lewat Janji\n(Cliff is_late, Model 1A)",
    "Efek +10 Hari Transit Aktual\n(Subsampel On-Time)",
    "Efek +10 Hari Padding Janji\n(Subsampel On-Time, n.s.)"
]
eff_vals = [
    ate["ols_is_late_stars"],
    att["att_review_stars"],
    m1a["is_late"]["coef"],
    ont_sub["actual_lead_cap"]["coef"] * 10.0,
    ont_sub["delay_days"]["coef"] * 10.0,
]
eff_errs = [
    ate["ols_se"] * 1.96,
    0.025,
    m1a["is_late"]["se"] * 1.96,
    ont_sub["actual_lead_cap"]["se"] * 10.0 * 1.96,
    ont_sub["delay_days"]["se"] * 10.0 * 1.96,
]
eff_cols = [RED, CORAL, AMBER, BLUE, "#94A3B8"]

y5 = np.arange(len(eff_labels))
ax1.barh(y5, eff_vals, xerr=eff_errs, height=0.54, color=eff_cols, capsize=3.5, ecolor=NAVY, zorder=3)
ax1.axvline(0, color=NAVY, lw=1.0)
for i, v in enumerate(eff_vals):
    if v < -0.05:
        ax1.text(v - 0.08, i, f"{v:+.2f}★", ha="right", va="center", fontsize=8.5, fontweight="bold", color=NAVY)
    else:
        ax1.text(v + 0.08, i, f"{v:+.3f}★\n(p=0,28 n.s.)", ha="left", va="center", fontsize=7.8, fontweight="bold", color=SLATE)

ax1.set_yticks(y5)
ax1.set_yticklabels(eff_labels, fontsize=8.1, fontweight="bold", color=NAVY)
ax1.invert_yaxis()
ax1.set_xlim(-2.45, 0.98)
ax1.set_xlabel("Perubahan Skor Review (Bintang, 95% CI)", fontsize=8.7, fontweight="bold", color=SLATE)
ax1.set_title("A. Efek Kausal: Janji vs Kecepatan Aktual", fontsize=10.1, fontweight="bold", color=NAVY, pad=10)
ax1.grid(axis="x", alpha=0.6, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)

m2 = r3["model_2_logit"]["coefs"]
or_labels = [
    "Terlambat Total\n(Model Biner)",
    "Lewat Janji (is_late)\n(Model 1A + Transit)",
    "Tambah 1 Item\n(Multi-item Order)",
    "Rasio Ongkir +100%\n(Freight/Price)",
    "Transit Aktual +10h\n(OR^10)",
    "Terlambat +10h Ekstra\n(OR^10)"
]
or_vals = [
    ate["logit_or"],
    m2["is_late"]["odds_ratio"],
    m2["item_count"]["odds_ratio"],
    m2["freight_ratio_cap"]["odds_ratio"],
    round(m2["actual_lead_cap"]["odds_ratio"] ** 10, 2),
    round(m2["delay_pos_cap"]["odds_ratio"] ** 10, 2),
]
or_cols = [RED, CORAL, AMBER, SLATE, BLUE, "#7C3AED"]
y6 = np.arange(len(or_labels))
ax2.barh(y6, or_vals, height=0.54, color=or_cols, zorder=3)
ax2.axvline(1.0, color=NAVY, ls="--", lw=1.0)
for i, v in enumerate(or_vals):
    ax2.text(v + 0.25, i, f"{v:.2f}x", ha="left", va="center", fontsize=8.5, fontweight="bold", color=NAVY)

ax2.set_yticks(y6)
ax2.set_yticklabels(or_labels, fontsize=8.1, fontweight="bold", color=NAVY)
ax2.invert_yaxis()
ax2.set_xlim(0, 15.5)
ax2.set_xlabel("Odds Ratio (Baseline = 1,0x)", fontsize=8.7, fontweight="bold", color=SLATE)
ax2.set_title("B. Faktor Risiko Bintang 1 (Logit OR)", fontsize=10.1, fontweight="bold", color=NAVY, pad=10)
ax2.grid(axis="x", alpha=0.6, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(w_pad=1.6)
plt.savefig(CHART_DIR / "chart5_causal_regression_horserace.png", dpi=300)
plt.close()

# ==============================================================================
# CHART 6: Seller SLA Risk Segmentation & What-If Business Simulation Impact
# ==============================================================================
seg_df = pd.DataFrame(r4["seller_segmentation"])
sim = r4["simulation"]

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.7), dpi=300, gridspec_kw={"width_ratios": [1.08, 1.02]})

tier_short = [
    "Critical Risk\n(>=25% Breach)\n150 seller",
    "High Risk\n(10-25%)\n250 seller",
    "Watchlist\n(5-10%)\n228 seller",
    "Healthy\n(<5%)\n582 seller",
    "Low Volume\n(<10 ord)\n1.739 seller"
]
y7 = np.arange(len(tier_short))
t_cols = [RED, CORAL, AMBER, TEAL, "#94A3B8"]
ax1.barh(y7, seg_df["breach_share_pct"], height=0.55, color=t_cols, zorder=3)
for i, row in seg_df.iterrows():
    txt = f"{row['breach_share_pct']:.1f}% breach | Late {row['tier_late_rate_pct']:.1f}% | ★{row['w_avg_review']:.2f}"
    ax1.text(row["breach_share_pct"] + 0.9, i, txt, va="center", ha="left", fontsize=7.5, fontweight="bold", color=NAVY)

ax1.set_yticks(y7)
ax1.set_yticklabels(tier_short, fontsize=7.9, fontweight="bold", color=NAVY)
ax1.invert_yaxis()
ax1.set_xlim(0, 72)
ax1.set_xlabel("Porsi dari Total 8.688 Pelanggaran SLA Seller (%)", fontsize=8.5, fontweight="bold", color=SLATE)
ax1.set_title("A. Segmentasi Risiko SLA Seller (82 Seller = 50% Breach)", fontsize=9.7, fontweight="bold", color=NAVY, pad=10)
ax1.grid(axis="x", alpha=0.6, zorder=0)
ax1.spines["top"].set_visible(False)
ax1.spines["right"].set_visible(False)

sc_labels = [
    "Baseline\nAktual",
    "Skenario A\nSLA 400 Seller",
    "Skenario B\nHub RJ & NE\n(60% Shift)",
    "Skenario C\nGabungan\n(A + B)"
]
late_counts = [
    sim["baseline"]["late_orders"],
    sim["baseline"]["late_orders"] - sim["scenario_a_seller_sla"]["late_orders_avoided"],
    sim["baseline"]["late_orders"] - sim["scenario_b_regional_hubs"]["late_orders_avoided"],
    sim["baseline"]["late_orders"] - sim["scenario_c_combined"]["late_orders_avoided"],
]
late_rates = [
    sim["baseline"]["late_rate_pct"],
    sim["scenario_a_seller_sla"]["new_late_rate_pct"],
    sim["scenario_b_regional_hubs"]["new_late_rate_pct"],
    sim["scenario_c_combined"]["new_late_rate_pct"],
]
avoided_1s = [
    0,
    sim["scenario_a_seller_sla"]["avoided_1star_reviews"],
    sim["scenario_b_regional_hubs"]["avoided_1star_reviews"],
    sim["scenario_c_combined"]["avoided_1star_reviews"],
]
s_cols = [SLATE, AMBER, BLUE, TEAL]
x8 = np.arange(len(sc_labels))
ax2.bar(x8, late_counts, width=0.54, color=s_cols, zorder=3)

for i, (cnt, lr, a1) in enumerate(zip(late_counts, late_rates, avoided_1s)):
    ax2.text(i, cnt + 160, f"{cnt:,}\n({lr:.2f}%)", ha="center", va="bottom", fontsize=8.2, fontweight="bold", color=NAVY)
    if i > 0:
        red_pct = 100.0 * (sim["baseline"]["late_orders"] - cnt) / sim["baseline"]["late_orders"]
        ax2.text(i, cnt * 0.50, f"-{red_pct:.1f}% Late\n-{a1} ★1", ha="center", va="center",
                 fontsize=7.9, fontweight="bold", color="white",
                 bbox=dict(boxstyle="round,pad=0.25", facecolor="#0F172A", alpha=0.48, edgecolor="none"))

ax2.set_xticks(x8)
ax2.set_xticklabels(sc_labels, fontsize=8.1, fontweight="bold", color=NAVY)
ax2.set_ylim(0, 9400)
ax2.set_ylabel("Jumlah Pesanan Terlambat", fontsize=8.7, fontweight="bold", color=SLATE)
ax2.set_title("B. Simulasi What-If: Penurunan Keterlambatan & ★1", fontsize=9.7, fontweight="bold", color=NAVY, pad=10)
ax2.grid(axis="y", alpha=0.6, zorder=0)
ax2.spines["top"].set_visible(False)
ax2.spines["right"].set_visible(False)

plt.tight_layout(w_pad=1.6)
plt.savefig(CHART_DIR / "chart6_seller_sla_and_simulation.png", dpi=300)
plt.close()

print("All 6 polished charts regenerated!")
