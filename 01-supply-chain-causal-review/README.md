# Proyek 1 — Supply Chain, Delivery Optimization & Causal Review Impact

[Beranda Portofolio](../README.md) · **Proyek 1** · [Proyek 2 →](../02-clv-retention-intelligence/README.md)

**Mu'ammar Barraq Alghozi** · Olist Brazilian E-Commerce · DuckDB SQL + Statsmodels

Studi kasus ini membedah janji kirim marketplace: di mana lead time pecah, koridor mana yang paling rapuh, dan seberapa besar keterlambatan secara kausal merusak skor review. Semua metrik berasal dari [`outputs/`](outputs/).

> [!IMPORTANT]
> Dari 95.082 order delivered yang bersih, **7.792 (8,2%)** tiba setelah tanggal estimasi. Order terlambat punya skor review rata-rata **2,563** dan **46,27%** ulasan 1 bintang, dibanding **4,2935** dan **6,59%** pada order tepat waktu. Efek kausal terkontrol: **−1,7127 bintang**.

---

## 1. Executive Summary

Olist menjanjikan lead time rata-rata **23,74 hari**, sementara realisasi rata-rata hanya **12,62 hari**. Buffer janji ini menyembunyikan dua fakta operasional:

- Transit kurir last-mile menyumbang **9,36 hari** atau sekitar 74% dari lead time aktual.
- Order terlambat justru mendapat janji lebih ketat (**21,97 hari**) tetapi realisasi **31,53 hari**, dengan median keterlambatan **5,81 hari**.

Akar masalah terlambat terbelah: **72,69%** order terlambat terjadi meski seller patuh SLA (`shipping_limit_date`); **27,31%** melibatkan pelanggaran SLA seller. Secara kausal, penalti terbesar muncul setelah hari ke-3 keterlambatan — *day-3 cliff* — ketika skor review jatuh dari 3,92 menjadi 2,80.

Rekomendasi operasional yang diuji secara counterfactual: tegakkan SLA pada 400 seller berisiko tinggi, plus geser 60% volume koridor defisit ke hub regional. Skenario gabungan menurunkan late rate dari **8,2%** menjadi **6,64%**.

---

## 2. Audit Data & Definisi Operasional

| Indikator | Nilai terverifikasi |
| --- | --- |
| Total order | 99.441 |
| Order delivered | 96.478 (97,02%) |
| Order delivered dengan 4 timestamp lengkap | 96.455 |
| Order bersih setelah filter kronologis | 95.082 |
| Rentang pembelian delivered | 2016-09-15 12:16:38 s.d. 2018-08-29 15:00:37 |
| Anomali carrier sebelum approved | 1.350 |
| Order delivered multi-seller | 1.275 |
| Order delivered multi-item | 9.635 |

Filter kebersihan: `order_status = 'delivered'`, empat timestamp tidak null, dan urutan `purchase ≤ approved ≤ carrier ≤ customer`. Untuk order multi-seller, koridor dan SLA memakai seller primer (item dengan harga tertinggi).

---

## 3. Dekomposisi Lead Time

![Dekomposisi lead time end-to-end untuk order tepat waktu versus terlambat](charts/chart1_leadtime_decomp.png)

*Gambar 1. Dekomposisi tiga tahap: approval, seller handoff, dan transit kurir, dibandingkan dengan janji estimasi.*

| Kelompok | Order | Pangsa | Approval (hari) | Seller handoff | Transit kurir | Total aktual | Janji | Delay vs estimasi | Breach SLA seller |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Tepat waktu | 87.290 | 91,8% | 0,39 | 2,63 | 7,91 | 10,93 | 23,90 | −12,97 | 7,52% |
| Terlambat | 7.792 | 8,2% | 0,50 | 5,35 | 25,68 | 31,53 | 21,97 | +9,56 | 27,31% |
| Keseluruhan | 95.082 | 100% | 0,40 | 2,85 | 9,36 | 12,62 | 23,74 | −11,13 | 9,14% |

Median total lead time nasional **10,27 hari**; P90 **23,16 hari**. Pada order terlambat, median transit kurir melonjak ke **23,92 hari** dan P90 ke **42,61 hari**.

> [!TIP]
> Mempercepat approval hampir tidak menggerakkan lead time: rata-rata tahap 1 hanya 0,40 hari. Pengungkit terbesar ada di handoff seller (P90 6,02 hari) dan terutama transit kurir (P90 18,95 hari).

---

## 4. Akar Masalah Keterlambatan

![Akar masalah order terlambat: breach SLA seller versus keterlambatan kurir](charts/chart2_rootcause_late.png)

*Gambar 2. Late rate melonjak 3,73× ketika seller melewati `shipping_limit_date`; 72,7% order terlambat tetap terjadi pada seller yang patuh SLA.*

| Indikator akar masalah | Nilai |
| --- | --- |
| Order breach SLA seller | 8.688 (9,14%) |
| Late rate jika seller breach | 24,49% |
| Late rate jika seller patuh | 6,56% |
| Pangsa order terlambat yang juga breach | 27,31% |
| Pangsa order terlambat murni kurir | 72,69% |
| Terlambat murni karena seller (akan on-time jika handoff tepat SLA) | 897 |
| Terlambat karena seller + kurir | 1.231 |

Implikasi: program SLA seller perlu, tetapi tidak cukup. Mayoritas keterlambatan adalah masalah jaringan last-mile dan koridor antarnegara bagian.

---

## 5. Koridor Logistik

![Matriks koridor logistik: late rate, jarak Haversine, dan volume](charts/chart3_corridor_matrix.png)

*Gambar 3. Koridor bervolume ≥500 order. SP→RJ menonjol: jarak median hanya 383 km, tetapi late rate 15,63%.*

| Tipe jalur | Order | Pangsa | GMV (R$) | Jarak median (km) | Lead median (hari) | Late rate | Pangsa seluruh late | Rasio ongkir | Review | 1★ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Inter-State | 60.911 | 64,06% | 10.612.371,38 | 656,9 | 12,85 | 9,35% | 73,13% | 18,29% | 4,093 | 10,86% |
| Intra-State | 34.171 | 35,94% | 4.600.706,60 | 96,3 | 6,62 | 6,13% | 26,87% | 12,99% | 4,261 | 7,71% |

Konsentrasi seller: SP menampung **1.849 seller (59,74%)**, diikuti PR 11,28% dan MG 7,88%. Pola ini membuat banyak kiriman jarak jauh berangkat dari satu hub asal.

### Koridor prioritas (volume ≥ 500, diurutkan late rate)

| Koridor | Order | GMV (R$) | Jarak median (km) | Lead median | Late rate | Order terlambat | % late nasional | Review | 1★ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SP→RJ | 8.060 | 1.239.978 | 383 | 12,9 | 15,63% | 1.260 | 16,17% | 3,88 | 16,03% |
| SP→CE | 952 | 179.191 | 2.316 | 18,4 | 15,55% | 148 | 1,90% | 3,97 | 12,29% |
| SP→BA | 2.279 | 371.507 | 1.448 | 17,7 | 14,96% | 341 | 4,38% | 3,87 | 14,26% |
| SP→ES | 1.443 | 215.095 | 761 | 13,7 | 14,28% | 206 | 2,64% | 4,05 | 11,30% |
| PR→RJ | 960 | 170.653 | 840 | 14,1 | 14,06% | 135 | 1,73% | 3,89 | 16,35% |
| SP→SP | 30.277 | 3.930.463 | 95 | 6,6 | 6,30% | 1.906 | 24,46% | 4,24 | 7,88% |
| RJ→RJ | 940 | 195.180 | 38 | 5,2 | 6,60% | 62 | 0,80% | 4,38 | 7,77% |

SP→RJ adalah anomali jarak-pendek: secara geografis dekat, tetapi late rate-nya setara koridor Nordeste yang berjarak >2.000 km. Koridor SP→AL (253 order, late rate 26,09%) dan SP→MA (480 order, 21,67%) lebih parah, namun volumenya di bawah ambang 500.

---

## 6. Dampak Kausal Keterlambatan terhadap Review

Sampel pemodelan: **94.443** order delivered bersih yang punya review. Rata-rata nasional **4,1537**; ulasan 1 bintang **9,79%**.

![Kurva cliff kausal: skor review dan probabilitas 1 bintang menurut bucket keterlambatan](charts/chart4_causal_cliff.png)

*Gambar 4. Skor review stabil di atas 4,13 selama order masih early/on-time, lalu jatuh tajam mulai keterlambatan 3–5 hari.*

| Bucket delay | Order | Pangsa | Review aktual | 1★ | 5★ | Koefisien vs on-time | Skor terkontrol |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Early >10 hari | 55.830 | 59,12% | 4,322 | 6,48% | 64,02% | +0,1913 | 4,3457 |
| Early 4–10 hari | 24.424 | 25,86% | 4,270 | 6,54% | 60,62% | +0,1204 | 4,2749 |
| Early 1–3 hari | 5.125 | 5,43% | 4,132 | 7,77% | 55,10% | −0,0144 | 4,1401 |
| On-time (0 hari) | 1.437 | 1,52% | 4,154 | 7,52% | 55,46% | 0 | 4,1545 |
| Late 1–2 hari | 2.088 | 2,21% | 3,915 | 10,30% | 46,74% | −0,2216 | 3,9329 |
| Late 3–5 hari | 1.460 | 1,55% | 2,805 | 38,77% | 25,41% | −1,3327 | 2,8218 |
| Late 6–10 hari | 1.852 | 1,96% | 1,890 | 64,42% | 10,37% | −2,2335 | 1,9210 |
| Late 11–20 hari | 1.381 | 1,46% | 1,660 | 70,17% | 6,23% | −2,4576 | 1,6969 |
| Late >20 hari | 846 | 0,90% | 1,754 | 69,27% | 8,16% | −2,3541 | 1,8004 |

![Horse-race regresi kausal dan odds ratio ulasan 1 bintang](charts/chart5_causal_regression_horserace.png)

*Gambar 5. Efek total terlambat −1,71 bintang konsisten antara OLS terkontrol dan stratified matching. Padding janji tidak signifikan pada subsample on-time.*

### Model 1A — OLS skor review (HC3)

R² = 0,1868; Adj. R² = 0,1864; N = 94.443.

| Variabel | Koefisien | SE | t | p |
| --- | --- | --- | --- | --- |
| Intercept | 5,1558 | 0,1419 | 36,33 | 5,65e-289 |
| `is_late` | −0,9091 | 0,0269 | −33,83 | 6,22e-251 |
| `delay_pos_cap` | −0,0312 | 0,0024 | −13,09 | 3,65e-39 |
| `actual_lead_cap` | −0,0291 | 0,0008 | −37,42 | 1,60e-306 |
| `log_price` | −0,0112 | 0,0066 | −1,69 | 0,090 |
| `freight_ratio_cap` | −0,0409 | 0,0227 | −1,80 | 0,071 |
| `item_count` | −0,3078 | 0,0119 | −25,76 | 2,57e-146 |

Horse-race terstandarisasi: `actual_lead_cap_z` = **−0,2544**, lebih besar dari `delay_pos_z` = **−0,1127**. Pada order yang sudah on-time, setiap +1 hari lead aktual masih menurunkan skor **0,0271 bintang** (p ≈ 1,6e-227), sementara sisa buffer janji tidak signifikan (koefisien 0,0006; p = 0,281).

### Model 2 — Logit probabilitas 1 bintang

Pseudo R² = 0,176.

| Variabel | Odds ratio | AME (pp) |
| --- | --- | --- |
| `is_late` | 4,296 | +10,50 |
| `delay_pos_cap` | 1,037 | +0,26 |
| `actual_lead_cap` | 1,045 | +0,32 |
| `item_count` | 1,724 | +3,92 |
| `freight_ratio_cap` | 1,263 | +1,68 |

### Efek total & robustness matching

| Uji | Hasil |
| --- | --- |
| OLS biner terkontrol (`is_late`) | −1,7127 bintang (SE 0,0195) |
| Logit biner | OR 12,53; AME +18,87 pp |
| Stratified exact matching (state × kategori × kuartil harga) | 1.050 strata; 7.601 order terlambat; ATT **−1,7105 bintang**; ATT 1★ **+39,34 pp** |

Kesimpulan kausal: yang dihukum pelanggan adalah **kenyataan terlambat dan lambatnya transit aktual**. Memanjangkan tanggal janji tidak memperbaiki skor pada order yang sudah tiba tepat waktu.

---

## 7. Segmentasi Risiko SLA Seller & Simulasi What-If

![Segmentasi risiko SLA seller dan dampak simulasi tiga skenario](charts/chart6_seller_sla_and_simulation.png)

*Gambar 6. 82 seller menanggung 50% pelanggaran SLA; skenario gabungan menurunkan order terlambat dari 7.792 menjadi 6.310.*

| Tier risiko | Seller | Pangsa seller | Order | Pangsa order | GMV (R$) | Breach | Pangsa breach | Late rate tier | Review tertimbang | 1★ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Critical (≥25% breach) | 150 | 5,09% | 8.434 | 8,87% | 1.463.932 | 2.946 | 33,91% | 13,29% | 3,807 | 16,21% |
| High (10–25%) | 250 | 8,48% | 18.705 | 19,67% | 2.927.454 | 2.801 | 32,24% | 8,87% | 4,123 | 10,29% |
| Watchlist (5–10%) | 228 | 7,73% | 20.750 | 21,82% | 3.406.995 | 1.480 | 17,03% | 8,80% | 4,142 | 9,50% |
| Healthy (<5%) | 582 | 19,74% | 41.217 | 43,35% | 6.028.938 | 766 | 8,82% | 6,47% | 4,234 | 8,31% |
| Low volume (<10) | 1.739 | 58,97% | 5.976 | 6,29% | 1.385.759 | 695 | 8,00% | 8,68% | 4,215 | 9,37% |

Pareto breach: **82 seller** untuk 50% pelanggaran, **317 seller** untuk 80%, dari 2.949 seller aktif.

### Simulasi counterfactual

Baseline: 7.792 order terlambat (8,2%), 9.249 ulasan 1 bintang, skor rata-rata 4,1537.

| Skenario | Aturan | Late dihindari | Late rate baru | 1★ dihindari | Skor baru | Dampak finansial |
| --- | --- | --- | --- | --- | --- | --- |
| A. SLA 400 seller | Seller aktif ≥10 order dan breach ≥10% | 620 (−7,96%) | 7,54% | 244 | 4,1664 | GMV terlindungi R$ 136.028 |
| B. Hub RJ & NE | Geser 60% volume koridor defisit ke fulfillment lokal | 911 (−11,69%) | 7,24% | 358 | 4,1868 | Hemat ongkir R$ 146.458 |
| C. Gabungan A+B | Setelah overlap 49 order | 1.482 (−19,02%) | 6,64% | 583 | 4,1971 | Hemat ongkir R$ 146.458 |

Skenario B memakai koridor menuju RJ (10.852 order, late rate 14,47%, benchmark intra-RJ 6,6%) dan menuju Nordeste (7.878 order, late rate 14,72%, benchmark 6,3%). Plafon SLA nasional jika **semua** seller patuh: 897 order terlambat murni-seller dapat dihindari.

---

## 8. Insights Bisnis & Rekomendasi

1. **Jangan kejar approval; kejar last-mile dan handoff.** Tahap approval hampir instan. 74% lead time ada di kurir, dan P90 transit 18,95 hari menjelaskan ekor keterlambatan.
2. **SP→RJ adalah prioritas nasional, bukan sekadar koridor jarak jauh.** 1.260 order terlambat (16,17% late nasional) terjadi pada jarak median 383 km. Ini kandidat pertama hub atau SLA kurir khusus.
3. **Day-3 cliff adalah ambang CX.** Keterlambatan 1–2 hari menurunkan skor ke 3,92; mulai hari ke-3 skor jatuh ke 2,80 dan 1★ melonjak ke 38,77%. Eskalasi recovery harus terjadi sebelum hari ketiga.
4. **Janji yang lebih longgar tidak menggantikan kecepatan aktual.** Pada order on-time, padding janji tidak signifikan, sementara setiap hari transit tambahan tetap menurunkan skor 0,0271 bintang.
5. **Kelola 400 seller high/critical risk sebagai portofolio SLA.** Mereka menahan 66,15% seluruh breach. Program A saja menghindari 620 order terlambat; dikombinasi dengan hub regional, 1.482 order.
6. **Sambungkan ke Proyek 2.** Review 1–2 bintang dan order pertama yang terlambat berkorelasi dengan repeat yang lebih rendah. Proteksi CX order #1 adalah input langsung untuk retensi.

---

## 9. Bedah Sintaks SQL & Python

<details>
<summary><strong>SQL 1 — Dekomposisi lead time dengan CTE dan window share</strong></summary>

Berkas lengkap: [`sql/02_leadtime_decomposition.sql`](sql/02_leadtime_decomposition.sql) · skrip: [`src/01_audit_and_leadtime.py`](src/01_audit_and_leadtime.py)

```sql
WITH order_ship AS (
    SELECT o.order_id, o.order_purchase_timestamp, o.order_approved_at,
           o.order_delivered_carrier_date, o.order_delivered_customer_date,
           o.order_estimated_delivery_date,
           MAX(oi.shipping_limit_date) AS shipping_limit_date
    FROM orders o
    INNER JOIN order_items oi ON o.order_id = oi.order_id
    WHERE o.order_status = 'delivered'
      AND o.order_approved_at >= o.order_purchase_timestamp
      AND o.order_delivered_carrier_date >= o.order_approved_at
      AND o.order_delivered_customer_date >= o.order_delivered_carrier_date
    GROUP BY 1,2,3,4,5,6
),
stages AS (
    SELECT order_id,
           EXTRACT(EPOCH FROM (order_approved_at - order_purchase_timestamp)) / 86400.0 AS stage1_approval_d,
           EXTRACT(EPOCH FROM (order_delivered_carrier_date - order_approved_at)) / 86400.0 AS stage2_seller_d,
           EXTRACT(EPOCH FROM (order_delivered_customer_date - order_delivered_carrier_date)) / 86400.0 AS stage3_carrier_d,
           CASE WHEN order_delivered_customer_date > order_estimated_delivery_date THEN 1 ELSE 0 END AS is_late
    FROM order_ship
)
SELECT CASE WHEN is_late = 1 THEN 'Terlambat (Late)' ELSE 'Tepat Waktu (On-Time)' END AS delivery_group,
       COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct
FROM stages
GROUP BY 1;
```

- **Tujuan Analitis:** memecah lead time menjadi tiga tahap yang bisa ditindaklanjuti, lalu membandingkan order tepat waktu versus terlambat.
- **Cara Kerja:** CTE `order_ship` mengunci grain order dan filter kronologis; `EXTRACT(EPOCH ...)/86400` mengubah interval menjadi hari; `SUM(COUNT(*)) OVER ()` menghitung pangsa tanpa subquery terpisah.
- **Target Output:** tabel `leadtime_by_group` pada [`outputs/01_leadtime_results.json`](outputs/01_leadtime_results.json).

</details>

<details>
<summary><strong>SQL 2 — Ranking koridor dengan DENSE_RANK dan cumulative late share</strong></summary>

Berkas lengkap: [`sql/05_top_corridors_window.sql`](sql/05_top_corridors_window.sql) · skrip: [`src/02_logistics_corridors.py`](src/02_logistics_corridors.py)

```sql
ranked AS (
    SELECT *,
           DENSE_RANK() OVER (ORDER BY late_rate_pct DESC) AS late_rank,
           ROUND(100.0 * PERCENT_RANK() OVER (ORDER BY late_rate_pct ASC), 1) AS late_pct_rank,
           ROUND(100.0 * late_orders / (SELECT SUM(is_late) FROM clean_orders), 2) AS pct_of_nat_late,
           ROUND(100.0 * SUM(late_orders) OVER (ORDER BY late_orders DESC)
                 / (SELECT SUM(is_late) FROM clean_orders), 2) AS cum_nat_late_share_by_vol
    FROM corridor_agg
)
SELECT * FROM ranked ORDER BY late_rate_pct DESC;
```

- **Tujuan Analitis:** meranking koridor bervolume ≥500 menurut late rate, sekaligus mengukur kontribusi volume keterlambatan nasional.
- **Cara Kerja:** `DENSE_RANK` memberi peringkat tanpa celah; `PERCENT_RANK` menempatkan koridor pada distribusi; window `SUM(...) OVER (ORDER BY late_orders DESC)` membentuk kurva kumulatif.
- **Target Output:** [`outputs/02_top_corridors.csv`](outputs/02_top_corridors.csv).

</details>

<details>
<summary><strong>SQL 3 — Jarak Haversine seller–customer</strong></summary>

Berkas lengkap: [`sql/04_lane_inter_vs_intra.sql`](sql/04_lane_inter_vs_intra.sql)

```sql
6371.0 * 2.0 * ASIN(SQRT(
    POWER(SIN(RADIANS(gc.lat - gs.lat) / 2.0), 2) +
    COS(RADIANS(gs.lat)) * COS(RADIANS(gc.lat)) *
    POWER(SIN(RADIANS(gc.lng - gs.lng) / 2.0), 2)
)) AS haversine_km
```

- **Tujuan Analitis:** mengukur jarak fisik koridor agar late rate tidak dibaca tanpa konteks geografi.
- **Cara Kerja:** koordinat median per prefix CEP diambil dari `geo_agg`; rumus Haversine memakai radius bumi 6.371 km.
- **Target Output:** kolom `mean_km` / `med_km` pada perbandingan Inter-State vs Intra-State.

</details>

<details>
<summary><strong>Python — OLS HC3, horse-race terstandarisasi, dan stratified matching</strong></summary>

Skrip lengkap: [`src/03_causal_review_modeling.py`](src/03_causal_review_modeling.py)

```python
formula_1a = (
    "review_score ~ is_late + delay_pos_cap + actual_lead_cap + "
    "log_price + freight_ratio_cap + item_count + C(customer_state) + C(cat_grp)"
)
m1a = smf.ols(formula_1a, data=df).fit(cov_type="HC3")

df["stratum"] = df["customer_state"] + "|" + df["cat_grp"] + "|" + df["price_q"].astype(str)
att_rev = np.average(valid[("mean_rev", 1)] - valid[("mean_rev", 0)], weights=w)
```

- **Tujuan Analitis:** memisahkan penalti “melewati janji” dari penalti “lambat secara absolut”, lalu menguji robustness tanpa asumsi linear penuh.
- **Cara Kerja:** OLS memakai standard error HC3; kontrol state dan kategori menyerap heterogenitas; matching exact pada state × kategori × kuartil harga menaksir ATT pada order terlambat.
- **Target Output:** [`outputs/03_causal_results.json`](outputs/03_causal_results.json).

</details>

<details>
<summary><strong>Python — Mesin simulasi counterfactual order-level</strong></summary>

Skrip lengkap: [`src/04_seller_sla_and_simulation.py`](src/04_seller_sla_and_simulation.py)

```python
flipped_a = target_a & (df["is_late"] == 1) & ((df["delay_days"] - df["breach_excess_d"]) <= 0)
late_red_b_rj = int(round(SHIFT_SHARE * rj_orders * max(0.0, rj_late_rate - rj_intra_late)))
late_red_c = late_red_a + late_red_b - overlap_late_ab
```

- **Tujuan Analitis:** menerjemahkan temuan kausal menjadi jumlah order terlambat yang dapat dihindari.
- **Cara Kerja:** Skenario A menggeser handoff ke `shipping_limit_date` dan menandai order yang akan menjadi on-time; Skenario B menerapkan benchmark intra-state pada 60% volume koridor defisit; Skenario C mengurangi overlap.
- **Target Output:** [`outputs/04_simulation_results.json`](outputs/04_simulation_results.json).

</details>

---

## 10. Peta Berkas

| Jenis | Lokasi |
| --- | --- |
| Query SQL | [`sql/`](sql/) |
| Skrip Python portabel | [`src/`](src/) |
| Hasil terverifikasi | [`outputs/`](outputs/) |
| Grafik 300 DPI | [`charts/`](charts/) |

Lanjut ke [Proyek 2 — CLV & Retention Intelligence](../02-clv-retention-intelligence/README.md).
