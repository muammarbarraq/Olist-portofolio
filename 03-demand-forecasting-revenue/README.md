# Proyek 3 — Demand Forecasting & Revenue Prediction

[Beranda Portofolio](../README.md) · [← Proyek 2](../02-clv-retention-intelligence/README.md) · **Proyek 3**

**Mu'ammar Barraq Alghozi** · Olist Brazilian E-Commerce · DuckDB SQL + Statsmodels + Scikit-learn

Studi kasus ini membangun sistem peramalan GMV marketplace: membersihkan batas waktu, membaca kalender Brasil, membandingkan 6 model, memetakan ABC-XYZ kategori, lalu menyusun tiga skenario kapasitas 12 minggu yang mencakup Black Friday 2018. Semua metrik berasal dari [`outputs/`](outputs/).

> [!IMPORTANT]
> Pada holdout 4 Jun – 19 Agu 2018 (77 hari / 11 minggu), model terbaik untuk GMV adalah **Holt-Winters ETS (Damped)** dengan WAPE harian **18,43%** dan WAPE mingguan **14,66%**. Proyeksi base case 12 minggu (3 Sep – 25 Nov 2018) adalah **R$ 3.499.301,28** dan **22.679** pesanan, dengan minggu Black Friday **R$ 483.685,81**.

---

## 1. Executive Summary

Deret waktu Olist tidak bisa dimodelkan mentah. Ekor kiri (sebelum 2017-01-09) hanya 311 order delivered; ekor kanan (setelah 2018-08-19) terpotong oleh cutoff ekstraksi. Jendela bersih yang dipakai:

- **588 hari** dan **84 minggu** penuh, 2017-01-09 s.d. 2018-08-19
- **94.997** order delivered, GMV **R$ 15.216.408,28**, AOV **R$ 160,18**
- Tidak ada hari dengan nol order

STL menunjukkan tren yang kuat (**0,7349**) dan musiman mingguan yang lebih lemah (**0,2672**). Senin adalah puncak (indeks GMV 115,31); Sabtu adalah palung (76,73). Black Friday 2017 melonjak **6,35×** baseline GMV harian; mogok sopir truk Mei 2018 memotong GMV **−43,4%**.

Untuk S&OP, agregasi mingguan lebih stabil daripada harian. Tiga skenario 12 minggu memberi rentang GMV **R$ 3,13 juta – R$ 3,84 juta** dan kebutuhan kapasitas kurir puncak **4,46× – 6,29×** hari normal.

---

## 2. Boundary Hygiene Deret Waktu

![Audit deret waktu GMV harian: zona truncation dan kejut event](charts/chart1_timeseries_audit.png)

*Gambar 1. Zona merah dikeluarkan dari pemodelan. Jendela bersih menampilkan tren naik 2017–2018, lonjakan Black Friday, dan lubang mogok truk Mei 2018.*

| Segmen | Semua order | Order delivered | GMV delivered (R$) | Item delivered | Rentang |
| --- | --- | --- | --- | --- | --- |
| Ekor kiri (< 2017-01-09) | 375 | 311 | 50.305,13 | 362 | 2016-09-04 s.d. 2017-01-08 |
| Jendela bersih | 97.845 | 94.997 | 15.216.408,28 | 108.516 | 2017-01-09 s.d. 2018-08-19 |
| Ekor kanan (> 2018-08-19) | 1.221 | 1.170 | 157.750,24 | 1.319 | 2018-08-20 s.d. 2018-10-17 |

| Ringkasan jendela bersih | Nilai |
| --- | --- |
| Hari / minggu | 588 / 84 |
| Hari tanpa order | 0 |
| Rata-rata order harian | 161,56 |
| Rata-rata GMV harian | R$ 25.878,25 |
| Rata-rata order mingguan | 1.130,92 |
| Rata-rata GMV mingguan | R$ 181.147,72 |
| GMV mingguan Q1 2018 | R$ 246.093,45 |
| GMV mingguan Q2 2018 | R$ 251.539,80 |
| GMV mingguan Jul–Agu 2018 | R$ 261.019,44 |

Pertumbuhan YoY Jan–Jul 2018 vs 2017 tetap positif, tetapi lajunya melandai: GMV Januari +746,0% (basis 2017 masih kecil), Juli +81,5%. Plateau 2018 inilah yang membuat tren damped lebih masuk akal daripada tren linear tanpa redaman.

| Bulan | Order 2017 | Order 2018 | YoY order | GMV 2017 (R$) | GMV 2018 (R$) | YoY GMV |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 750 | 7.069 | 842,5% | 127.482,37 | 1.078.442,72 | 746,0% |
| 2 | 1.653 | 6.555 | 296,6% | 271.239,32 | 966.836,85 | 256,5% |
| 3 | 2.546 | 7.003 | 175,1% | 414.330,95 | 1.120.726,70 | 170,5% |
| 4 | 2.303 | 6.798 | 195,2% | 390.812,40 | 1.133.264,96 | 190,0% |
| 5 | 3.546 | 6.749 | 90,3% | 566.851,40 | 1.129.246,12 | 99,2% |
| 6 | 3.135 | 6.099 | 94,5% | 490.050,37 | 1.012.202,49 | 106,6% |
| 7 | 3.872 | 6.159 | 59,1% | 566.299,08 | 1.027.840,54 | 81,5% |

---

## 3. Dekomposisi STL, Kalender, dan Kejut Event

![STL trend, pola hari, siklus gajian, dan multiplier event](charts/chart2_stl_calendar.png)

*Gambar 2. Kekuatan tren 0,735. Hari kerja 35,4% lebih tinggi daripada akhir pekan. Awal bulan (gajian) mengangkat indeks; Black Friday 2017 adalah outlier +535,2% GMV.*

| Pola kalender | Nilai |
| --- | --- |
| Kekuatan tren STL | 0,7349 |
| Kekuatan musiman mingguan | 0,2672 |
| Hari puncak | Senin · GMV R$ 29.222,22 · 180,1 order · indeks 115,31 |
| Hari palung | Sabtu · GMV R$ 19.444,93 · 119,99 order · indeks 76,73 |
| Rasio puncak/palung | 1,50 |
| GMV weekday vs weekend | +35,4% |
| Order weekday vs weekend | +33,6% |
| Lift gajian (tgl 1–10 vs 21–31) | +4,61% GMV |

| Fase bulan | Hari | Order rata-rata | GMV rata-rata (R$) | Indeks vs tren |
| --- | --- | --- | --- | --- |
| Awal bulan (tgl 1–10) | 192 | 165,40 | 26.871,81 | 101,96 |
| Tengah bulan (tgl 11–20) | 199 | 162,44 | 26.063,57 | 101,46 |
| Akhir bulan (tgl 21–31) | 190 | 145,04 | 23.039,92 | 97,47 |

| Event | Jendela | Multiplier order | Δ order | Multiplier GMV | Δ GMV |
| --- | --- | --- | --- | --- | --- |
| Black Friday 2017 (1 hari) | 2017-11-24 | 7,03× | +602,8% | 6,35× | +535,2% |
| Cyber Week 2017 (7 hari) | 2017-11-24 s.d. 11-30 | 2,94× | +193,8% | 2,55× | +155,1% |
| Pasca-BF (1–14 Des 2017) | 14 hari | 1,43× | +42,7% | 1,31× | +30,9% |
| Libur akhir Des (15–31 Des 2017) | 17 hari | 0,81× | −18,8% | 0,72× | −28,0% |
| Karnaval 2018 | 2018-02-09 s.d. 02-14 | 0,91× | −8,9% | 0,87× | −12,5% |
| Pra-Dia das Mães 2018 | 2018-05-01 s.d. 05-12 | 1,19× | +19,5% | 1,19× | +18,6% |
| Mogok sopir truk | 2018-05-21 s.d. 05-31 | 0,54× | −46,4% | 0,57× | −43,4% |
| Pra-Dia dos Namorados | 2018-06-01 s.d. 06-11 | 0,96× | −4,0% | 1,01× | +0,6% |

Hari tersibuk: **2017-11-24** dengan 1.147 order dan GMV R$ 175.320,05.

> [!TIP]
> Jangan biarkan Black Friday mendistorsi baseline. Peramalan memakai tren damped + dummy kalender, lalu mengalikan minggu BF secara terpisah. Mogok truk diperlakukan sebagai kejutan eksogen, bukan musiman.

---

## 4. Horse-Race 6 Model pada Holdout 11 Minggu

Desain backtest: latih 2017-01-09 s.d. 2018-06-03 (511 hari); uji 2018-06-04 s.d. 2018-08-19 (77 hari / 11 minggu). Enam model: Seasonal Naive (DOW), Holt-Winters ETS (Damped), SARIMAX + Exog, Ridge, HistGradientBoosting, dan Hybrid Ensemble (ETS+Ridge).

![Aktual versus prediksi GMV mingguan dan perbandingan WAPE](charts/chart3_backtest_horserace.png)

*Gambar 3. ETS Damped paling dekat dengan aktual mingguan (WAPE 14,7%). Model ML menangkap sebagian pola, tetapi kalah akurat pada holdout GMV.*

### GMV harian

| Model | WAPE | MAPE | sMAPE | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- |
| Holt-Winters ETS (Damped) | **18,43%** | 22,29% | 19,05% | 6.626,88 | 8.472,18 | +3,57% |
| Hybrid Ensemble (ETS+Ridge) | 19,00% | 23,55% | 19,66% | 6.832,81 | 8.670,58 | +5,65% |
| SARIMAX + Exog | 19,87% | 25,57% | 20,13% | 7.146,06 | 9.514,73 | +15,18% |
| Ridge Regression (ML) | 20,20% | 25,47% | 20,86% | 7.263,77 | 9.077,32 | +7,73% |
| Seasonal Naive (DOW) | 21,29% | 27,13% | 21,53% | 7.655,65 | 9.834,74 | +12,89% |
| HistGradientBoosting (ML) | 21,79% | 27,26% | 22,10% | 7.836,67 | 9.735,90 | +11,27% |

### GMV mingguan

| Model | WAPE | MAPE | sMAPE | MAE | RMSE | Bias |
| --- | --- | --- | --- | --- | --- | --- |
| Holt-Winters ETS (Damped) | **14,66%** | 16,15% | 14,88% | 36.904,91 | 45.271,42 | +3,57% |
| Hybrid Ensemble (ETS+Ridge) | 15,37% | 17,18% | 15,56% | 38.692,95 | 46.669,58 | +5,65% |
| Ridge Regression (ML) | 16,08% | 18,20% | 16,21% | 40.480,97 | 48.796,50 | +7,73% |
| SARIMAX + Exog | 16,12% | 19,17% | 16,14% | 40.574,66 | 53.576,40 | +15,18% |
| HistGradientBoosting (ML) | 16,75% | 19,23% | 16,74% | 42.172,29 | 51.716,28 | +11,27% |
| Seasonal Naive (DOW) | 18,10% | 20,94% | 18,00% | 45.565,72 | 55.733,15 | +12,89% |

### Order harian

| Model | WAPE | Bias |
| --- | --- | --- |
| SARIMAX + Exog | **17,04%** | +11,35% |
| Holt-Winters ETS (Damped) | 17,47% | −3,36% |
| Hybrid Ensemble (ETS+Ridge) | 17,64% | +0,76% |
| Ridge Regression (ML) | 19,26% | +4,87% |
| Seasonal Naive (DOW) | 19,95% | +10,11% |
| HistGradientBoosting (ML) | 24,97% | +8,68% |

Untuk volume order, SARIMAX sedikit lebih akurat; untuk GMV — metrik S&OP utama — ETS Damped menang. Bias ETS hanya +3,57%, jauh lebih kecil daripada SARIMAX (+15,18%).

### Cross-validation rolling

| Model | CV Mean WAPE | CV Std WAPE | CV Mean MAPE | CV Mean RMSE |
| --- | --- | --- | --- | --- |
| Seasonal Naive (DOW) | 15,83% | 6,43 | 17,48% | 6.922,86 |
| Hybrid Ensemble (ETS+Ridge) | 16,56% | 4,93 | 18,34% | 7.176,58 |
| Ridge Regression (ML) | 16,64% | 5,35 | 19,00% | 7.328,87 |
| Holt-Winters ETS (Damped) | 17,23% | 4,98 | 18,53% | 7.305,47 |
| SARIMAX + Exog | 17,60% | 6,85 | 20,37% | 7.627,13 |
| HistGradientBoosting (ML) | 18,49% | 2,74 | 20,96% | 8.334,67 |

CV rata-rata sedikit memenangkan Seasonal Naive, tetapi simpangan bakunya lebih besar (6,43). ETS dipilih karena performa holdout GMV terbaik dan bias rendah — kriteria yang lebih relevan untuk perencanaan 12 minggu ke depan.

![Koefisien Ridge dan diagnostik residual ETS](charts/chart4_features_residuals.png)

*Gambar 4. Ridge menempatkan flag Black Friday (+6,14 ribu) dan tren log sebagai pendorong utama. Residual holdout ETS berpusat di −R$ 1.284,97 dengan std R$ 8.374,17.*

Fitur Ridge teratas (koefisien standar): `is_black_friday` 6.139,74; `log_t` 2.836,02; `is_cyber_week` 2.406,74; `is_truckers_strike` −2.342,69; `lag_7` 1.888,94. Diagnostik Ljung-Box residual ETS pada lag 7 dan 14 menolak white noise (p = 0,0), artinya masih ada autokorelasi musiman yang belum terserap — alasan tambahan untuk merencanakan dengan interval, bukan titik tunggal.

---

## 5. Matriks ABC-XYZ Kategori

Klasifikasi ABC memakai pangsa GMV kumulatif (A ≤ 80%, B ≤ 95%, C sisanya). XYZ memakai koefisien variasi GMV mingguan: X ≤ 0,55; Y ≤ 0,90; Z > 0,90. Total **74 kategori**.

![Matriks ABC-XYZ 74 kategori dan pertumbuhan kelas A](charts/chart5_abc_xyz_categories.png)

*Gambar 5. 17 kategori kelas A menopang ~80% GMV. Enam kategori AX paling stabil; health_beauty dan watches_gifts adalah AY bervolume tinggi.*

| Kelas | X (stabil) | Y (sedang) | Z (volatil) | Total |
| --- | --- | --- | --- | --- |
| A | 6 | 11 | 0 | 17 |
| B | 0 | 9 | 7 | 16 |
| C | 0 | 3 | 38 | 41 |
| Total | 6 | 23 | 45 | 74 |

Tidak ada kategori AZ: item bernilai tinggi di Olist tidak sekaligus sangat volatil pada grain mingguan. Kelas C didominasi Z (38 dari 41) — kandidat make-to-order atau safety stock minimal.

### Enam kategori teratas & proyeksi 12 minggu

| Kategori | ABC-XYZ | CV mingguan | GMV 12 minggu terakhir (R$) | Proyeksi 12 minggu (R$) | GMV minggu BF (R$) | Multiplier BF 2017 | Multiplier BF 2018 yang dipakai |
| --- | --- | --- | --- | --- | --- | --- | --- |
| health_beauty | AY | 0,606 | 370.889,40 | 573.174,23 | 127.027,13 | 3,72 | 3,00 |
| watches_gifts | AY | 0,623 | 280.853,74 | 341.657,81 | 57.381,16 | 2,43 | 2,14 |
| bed_bath_table | AX | 0,492 | 226.154,34 | 277.318,76 | 54.836,62 | 3,11 | 2,68 |
| sports_leisure | AX | 0,487 | 175.482,08 | 240.782,06 | 36.446,92 | 2,16 | 1,93 |
| computers_accessories | AY | 0,608 | 147.325,99 | 203.915,43 | 38.582,08 | 2,93 | 2,55 |
| furniture_decor | AX | 0,503 | 159.461,78 | 226.128,58 | 49.552,98 | 3,47 | 2,98 |

Kelas A dengan pertumbuhan H1 2018 vs H2 2017 tertinggi: housewares +93,9%, auto +79,1%, baby +78,2%, health_beauty +70,6%. Yang menyusut: toys −39,1% dan cool_stuff −23,2%.

---

## 6. Proyeksi 12 Minggu & Tiga Skenario Kapasitas

Jendela maju: **2018-09-03 s.d. 2018-11-25** (12 minggu penuh, mencakup Black Friday 2018). Base case memakai ETS + kalender, dengan multiplier BF diredam 80% dari intensitas 2017.

![Proyeksi GMV mingguan dengan interval 80%/95% dan tiga skenario kapasitas](charts/chart6_forward_forecast_scenarios.png)

*Gambar 6. Base case 12 minggu R$ 3,50 juta. Minggu BF melonjak ke R$ 483,7 ribu (UB 95% R$ 676,9 ribu). Skenario Upside membutuhkan buffer stok 2,25× minggu normal.*

| Metrik base case | Nilai |
| --- | --- |
| GMV 12 minggu | R$ 3.499.301,28 |
| Interval 80% | R$ 3.229.585,09 – R$ 3.767.309,05 |
| Interval 95% | R$ 3.094.963,99 – R$ 3.900.333,71 |
| Order 12 minggu | 22.679 |
| GMV minggu normal | R$ 274.146,86 |
| Order minggu normal | 1.761,2 |
| GMV minggu BF | R$ 483.685,81 |
| UB 95% minggu BF | R$ 676.914,46 |
| Order minggu BF | 3.306 |
| Multiplier minggu BF | 1,78× |
| Order hari puncak BF | 1.318 |
| SD error relatif mingguan | 0,1781 |

| Skenario | GMV 12 minggu (R$) | Order 12 minggu | GMV minggu BF | Order minggu BF | Order hari puncak BF | Buffer stok vs minggu normal | Multiplier kurir vs hari normal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Konservatif (slowdown −10%) | 3.125.186,86 | 20.254 | 411.132,94 | 2.810 | 1.121 | 1,60× | 4,46× |
| Base Case (ETS + Kalender) | 3.499.301,28 | 22.679 | 483.685,81 | 3.306 | 1.318 | 1,88× | 5,24× |
| Upside (Promo + Retensi P2) | 3.837.287,68 | 24.869 | 580.422,97 | 3.967 | 1.582 | 2,25× | 6,29× |

Skenario Upside memakai lift retensi +8% dari Proyek 2 plus intensitas penuh Black Friday 2017. Implikasi Proyek 1: kapasitas kurir puncak 5,24× hari normal akan memperburuk late rate jika SLA last-mile tidak dikunci sebelum November.

---

## 7. Insights Bisnis & Rekomendasi

1. **Bersihkan batas waktu sebelum memodelkan.** 311 order di ekor kiri dan 1.170 order di ekor kanan akan membuat MAPE terlihat lebih baik atau lebih buruk secara artifisial.
2. **Pakai ETS Damped sebagai model GMV produksi.** Holdout WAPE 18,43% harian / 14,66% mingguan, bias +3,57%. Ridge dan boosting berguna sebagai challenger dan pembaca fitur, bukan juara holdout.
3. **Rencanakan pada grain mingguan.** WAPE turun dari 18,43% ke 14,66% hanya dengan agregasi — sesuai ritme S&OP.
4. **Kalender Brasil adalah fitur, bukan noise.** Senin, awal bulan, Black Friday, dan mogok truk menggeser GMV puluhan hingga ratusan persen. Model tanpa dummy event akan under-forecast puncak dan over-forecast krisis.
5. **Kelola persediaan menurut ABC-XYZ.** 6 kategori AX bisa di-replenish dengan safety stock rendah; 11 kategori AY butuh buffer lebih tebal; 38 kategori CZ jangan ditimbun.
6. **Kunci kapasitas sebelum Black Friday.** Base case meminta 1.318 order di hari puncak (5,24× hari normal). Tanpa kapasitas kurir dan SLA seller dari Proyek 1, lonjakan permintaan akan berubah menjadi lonjakan keterlambatan dan ulasan 1 bintang.

---

## 8. Bedah Sintaks SQL & Python

<details>
<summary><strong>SQL 1 — Date spine harian dan rolling window 7/28 hari</strong></summary>

Berkas lengkap: [`sql/02_daily_spine_rolling_windows.sql`](sql/02_daily_spine_rolling_windows.sql) · skrip: [`src/01_audit_and_timeseries.py`](src/01_audit_and_timeseries.py)

```sql
WITH date_spine AS (
    SELECT CAST(gs AS DATE) AS order_date
    FROM generate_series(DATE '2017-01-09', DATE '2018-08-19', INTERVAL 1 DAY) t(gs)
)
SELECT ds.order_date,
       COALESCE(d.orders, 0) AS orders,
       ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
           ORDER BY ds.order_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
       ), 2) AS gmv_ma7,
       ROUND(AVG(COALESCE(d.delivered_gmv, 0)) OVER (
           ORDER BY ds.order_date ROWS BETWEEN 27 PRECEDING AND CURRENT ROW
       ), 2) AS gmv_ma28
FROM date_spine ds
LEFT JOIN daily_agg d ON ds.order_date = d.order_date;
```

- **Tujuan Analitis:** memastikan setiap hari di jendela bersih muncul, termasuk hari sepi, lalu menghitung moving average tanpa look-ahead.
- **Cara Kerja:** `generate_series` membentuk spine 588 hari; `LEFT JOIN` mengisi nol bila perlu; `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW` adalah rolling 7 hari.
- **Target Output:** [`outputs/daily_clean_ts.csv`](outputs/daily_clean_ts.csv).

</details>

<details>
<summary><strong>SQL 2 — Agregasi mingguan dengan LAG WoW dan YoY</strong></summary>

Berkas lengkap: [`sql/04_weekly_rolling_yoy.sql`](sql/04_weekly_rolling_yoy.sql)

```sql
ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 1) OVER (ORDER BY week_start))
      / NULLIF(LAG(delivered_gmv, 1) OVER (ORDER BY week_start), 0), 2) AS wow_gmv_pct,
ROUND(100.0 * (delivered_gmv - LAG(delivered_gmv, 52) OVER (ORDER BY week_start))
      / NULLIF(LAG(delivered_gmv, 52) OVER (ORDER BY week_start), 0), 2) AS yoy_gmv_pct
```

- **Tujuan Analitis:** menyediakan deret 84 minggu untuk ETS mingguan dan pembanding YoY.
- **Cara Kerja:** `DATE_TRUNC('week', ...)` mengunci Senin; `LAG(..., 1)` = WoW; `LAG(..., 52)` = YoY; `NULLIF` mencegah pembagian nol.
- **Target Output:** [`outputs/weekly_clean_ts.csv`](outputs/weekly_clean_ts.csv).

</details>

<details>
<summary><strong>SQL 3 — Matriks ABC-XYZ dengan grid kategori × minggu</strong></summary>

Berkas lengkap: [`sql/06_abc_xyz_categories.sql`](sql/06_abc_xyz_categories.sql) · skrip: [`src/04_abc_xyz_and_forward_forecast.py`](src/04_abc_xyz_and_forward_forecast.py)

```sql
ROUND(STDDEV_SAMP(wk_gmv) / NULLIF(AVG(wk_gmv), 0), 3) AS cv_wk_gmv,
ROUND(100.0 * SUM(cs.total_gmv) OVER (ORDER BY cs.total_gmv DESC)
      / SUM(cs.total_gmv) OVER (), 2) AS cum_gmv_pct
-- ABC: A jika cum_gmv_pct <= 80; XYZ: X jika cv <= 0.55
```

- **Tujuan Analitis:** memisahkan kategori bernilai tinggi yang stabil dari kategori kecil yang volatil.
- **Cara Kerja:** `CROSS JOIN` kategori × 84 minggu memastikan minggu tanpa penjualan tetap masuk CV; window kumulatif membentuk kelas ABC.
- **Target Output:** [`outputs/abc_xyz_categories.csv`](outputs/abc_xyz_categories.csv).

</details>

<details>
<summary><strong>Python — STL robust dan kekuatan tren Hyndman</strong></summary>

Skrip lengkap: [`src/02_decomposition_and_events.py`](src/02_decomposition_and_events.py)

```python
stl_gmv = STL(daily["delivered_gmv"].values, period=7, robust=True).fit()
trend_strength = max(0.0, 1.0 - var_resid / var_trend_resid)
seasonal_strength = max(0.0, 1.0 - var_resid / var_seas_resid)
```

- **Tujuan Analitis:** memisahkan tren, musiman mingguan, dan residual agar Black Friday tidak menarik garis tren.
- **Cara Kerja:** `STL(..., robust=True)` menahan outlier; formula Hyndman membandingkan varians residual terhadap tren+residual dan musiman+residual.
- **Target Output:** [`outputs/02_decomposition_summary.json`](outputs/02_decomposition_summary.json) (`trend_strength` 0,7349; `seasonal_strength` 0,2672).

</details>

<details>
<summary><strong>Python — Horse-race 6 model dan metrik WAPE</strong></summary>

Skrip lengkap: [`src/03_forecasting_backtest.py`](src/03_forecasting_backtest.py)

```python
wape = 100.0 * np.sum(np.abs(err)) / np.sum(y_true)
ets_mod = ExponentialSmoothing(
    clean_y.values,
    trend="add",
    damped_trend=True,
    seasonal="add",
    seasonal_periods=7,
    initialization_method="estimated",
).fit(optimized=True)
```

- **Tujuan Analitis:** memilih model GMV yang paling akurat dan paling tidak bias pada 11 minggu holdout.
- **Cara Kerja:** setiap model dilatih hanya pada data sampai 2018-06-03; WAPE dipilih karena stabil terhadap hari bervolume kecil; bias memantau over/under-forecast sistematis.
- **Target Output:** [`outputs/03_backtest_summary.json`](outputs/03_backtest_summary.json) dan [`outputs/cv_summary.csv`](outputs/cv_summary.csv).

</details>

---

## 9. Peta Berkas

| Jenis | Lokasi |
| --- | --- |
| Query SQL | [`sql/`](sql/) |
| Skrip Python portabel | [`src/`](src/) |
| Hasil terverifikasi | [`outputs/`](outputs/) |
| Grafik 300 DPI | [`charts/`](charts/) |

Kembali ke [Beranda Portofolio](../README.md) atau ulangi [Proyek 1](../01-supply-chain-causal-review/README.md).
