# Proyek 2 — Customer Lifetime Value & Retention Intelligence

[Beranda Portofolio](../README.md) · [← Proyek 1](../01-supply-chain-causal-review/README.md) · **Proyek 2** · [Proyek 3 →](../03-demand-forecasting-revenue/README.md)

**Mu'ammar Barraq Alghozi** · Olist Brazilian E-Commerce · DuckDB SQL + BG/NBD

Studi kasus ini mengukur seberapa rapuh retensi marketplace Olist: hampir semua pelanggan hanya belanja sekali, jendela repeat sejati tersebar hingga 90 hari, dan nilai 12 bulan ke depan jauh lebih kecil daripada CLV historis. Semua metrik berasal dari [`outputs/`](outputs/).

> [!IMPORTANT]
> Dari 93.358 pelanggan delivered, repeat mentah hanya **3,00%**. Setelah order same-day dipisahkan, true repeat (>24 jam) tinggal **2,13%** (1.991 pelanggan). Retensi kohort tertimbang di M+1 hanya **0,483%**. Mesin pertumbuhan Olist saat ini adalah akuisisi + nilai order pertama, bukan loyalitas berulang.

---

## 1. Executive Summary

Olist memakai `customer_id` unik per order. Identitas pelanggan yang benar adalah `customer_unique_id`: 96.478 order delivered berasal dari **93.358** pelanggan unik. Audit ini mengubah narasi retensi:

- 90.557 pelanggan (**97,0%**) hanya punya 1 order dan menyumbang **94,39%** GMV delivered (**R$ 15.424.463,65**).
- 28,92% dari repeat mentah adalah pecahan same-day, bukan loyalitas.
- Segmen Whale (one-timer bernilai tinggi) hanya 9,07% pelanggan tetapi **34,9%** GMV, dengan CLV historis rata-rata **R$ 635,54**.
- Model BG/NBD + Gamma-Gamma memprediksi GMV forward 12 bulan portofolio **R$ 244.763,98** — jauh di bawah nilai historis karena probabilitas hidup pelanggan sangat rendah.

Program retensi yang paling masuk akal adalah CRM di golden window 90 hari untuk Whale + Recent One-Timers, proteksi CX order pertama (sambungan Proyek 1), dan cross-sell kategori sticky.

---

## 2. Audit Identitas Pelanggan & True Repeat

| Indikator | Nilai |
| --- | --- |
| Total order | 99.441 |
| `customer_id` unik | 99.441 |
| `customer_unique_id` unik (semua status) | 96.096 |
| Order delivered | 96.478 |
| Pelanggan unik delivered | 93.358 |
| GMV delivered (item + ongkir) | R$ 15.424.463,65 |
| GMV item delivered | R$ 13.221.498,11 |
| Repeat mentah (≥2 order) | 2.801 (3,00%) |
| Repeat hanya same-day (≤24 jam) | 810 |
| True repeat >24 jam | 1.991 (2,13%) |
| True repeat >7 hari | 1.837 (1,97%) |
| Pangsa repeat yang same-day | 28,92% |

![Arsitektur repeat purchase dan kurva Pareto konsentrasi CLV](charts/chart1_repeat_pareto.png)

*Gambar 1. CLV historis naik dari R$ 161 (1×) ke R$ 795 (4×+), tetapi 97% pelanggan tetap one-timer. Top 20% pelanggan menguasai 53,54% GMV.*

### Tangga frekuensi

| Tier | Pelanggan | Pangsa | Order | GMV (R$) | Pangsa GMV | CLV rata-rata | CLV median | AOV | Lifespan (hari) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1× One-Time | 90.557 | 97,00% | 90.557 | 14.559.509,03 | 94,39% | 160,78 | 105,41 | 160,78 | 0,0 |
| 2× Repeat | 2.573 | 2,76% | 5.146 | 749.207,49 | 4,86% | 291,18 | 218,94 | 145,59 | 82,0 |
| 3× Loyal | 181 | 0,19% | 543 | 78.383,51 | 0,51% | 433,06 | 331,11 | 144,35 | 145,0 |
| 4×+ VIP | 47 | 0,05% | 232 | 37.363,62 | 0,24% | 794,97 | 663,02 | 171,82 | 206,2 |

### Konsentrasi Pareto

| Potongan pelanggan | Jumlah | GMV kumulatif (R$) | Pangsa GMV | CLV minimum di bucket |
| --- | --- | --- | --- | --- |
| Top 1% | 934 | 1.596.094,44 | 10,35% | 1.097,70 |
| Top 5% | 4.670 | 4.134.192,47 | 26,80% | 469,78 |
| Top 10% | 9.340 | 5.901.942,58 | 38,26% | 318,00 |
| Top 20% | 18.680 | 8.258.242,20 | 53,54% | 208,54 |
| Top 50% | 46.700 | 12.459.293,79 | 80,78% | 107,78 |

Olist **tidak** mengikuti Pareto 80/20 klasik. Untuk mencapai 80,78% GMV dibutuhkan 50% pelanggan. Konsentrasi ada, tetapi lebih landai karena basis one-timer sangat besar.

---

## 3. Kohort Akuisisi & Kurva Retensi

![Heatmap retensi kohort bulanan dan kurva akumulasi revenue per pelanggan](charts/chart2_cohort_retention.png)

*Gambar 2. Retensi M+1 hampir selalu di bawah 1%. Revenue kumulatif per pelanggan hanya naik dari R$ 162,17 (M+0) ke R$ 166,74 (M+12).*

Kurva tertimbang hanya memakai kohort yang sudah matang pada offset tersebut.

| Offset | Kohort eligible | Pelanggan eligible | Pelanggan aktif | Retensi tertimbang | Revenue inkremental / pelanggan |
| --- | --- | --- | --- | --- | --- |
| M+0 | 20 | 93.094 | 93.094 | 100,000% | 162,17 |
| M+1 | 19 | 86.950 | 420 | 0,483% | 0,77 |
| M+2 | 18 | 81.001 | 273 | 0,337% | 0,52 |
| M+3 | 17 | 75.123 | 192 | 0,256% | 0,37 |
| M+6 | 14 | 55.261 | 128 | 0,232% | 0,37 |
| M+9 | 11 | 36.793 | 59 | 0,160% | 0,26 |
| M+12 | 8 | 21.401 | 36 | 0,168% | 0,26 |

Multiplier revenue M+12 vs M+0 = **1,0282**. Artinya, hampir seluruh nilai pelanggan terealisasi pada order pertama. Program CRM yang menunggu “bulan kedua” sudah terlambat untuk 99%+ basis.

---

## 4. Inter-Purchase Time & Golden Window

![Distribusi IPT order 1 ke 2 dan akselerasi ritme repeat](charts/chart3_ipt_golden_window.png)

*Gambar 3. 30,4% transisi order #1→#2 terjadi di hari yang sama. Di antara true repeat, 54,1% terjadi dalam 90 hari; median IPT 76,8 hari.*

| Segmen IPT | Transisi | Mean (hari) | Median | P25 | P75 | P90 |
| --- | --- | --- | --- | --- | --- | --- |
| Order 1→2 (termasuk same-day) | 2.801 | 81,21 | 28,98 | 0,00 | 126,26 | 246,31 |
| Order 1→2 true repeat >24 jam | 1.948 | 116,75 | 76,76 | 24,23 | 179,56 | 292,65 |
| Order 2→3 true repeat >24 jam | 172 | 83,17 | 55,00 | 22,03 | 117,03 | 203,84 |
| Semua transisi true repeat >24 jam | 2.198 | 112,34 | 71,41 | 23,22 | 171,20 | 280,81 |

| Jendela order #1→#2 | Transisi | GMV order #2 rata-rata | % semua repeat | % true repeat | Kumulatif true repeat |
| --- | --- | --- | --- | --- | --- |
| ≤1 hari (same-day) | 853 | 140,85 | 30,45% | 0,00% | 0,00% |
| 2–7 hari | 162 | 157,33 | 5,78% | 8,32% | 8,32% |
| 8–30 hari | 397 | 155,44 | 14,17% | 20,38% | 28,70% |
| 31–60 hari | 295 | 145,16 | 10,53% | 15,14% | 43,84% |
| 61–90 hari | 200 | 153,74 | 7,14% | 10,27% | 54,11% |
| 91–180 hari | 409 | 143,77 | 14,60% | 21,00% | 75,11% |
| >180 hari | 485 | 142,94 | 17,32% | 24,90% | 100,01% |

> [!TIP]
> Golden window CRM yang terukur: **≤90 hari** setelah order pertama, ketika 54,11% true repeat sudah terjadi. Median IPT memendek dari 76,76 hari (order 1→2) menjadi 55,00 hari (order 2→3) — ritme loyalitas berakselerasi setelah pembelian kedua.

---

## 5. Segmentasi RFM yang Disesuaikan dengan Basis 97% One-Timer

RFM klasik kuintil frekuensi tidak informatif ketika 97% pelanggan punya F=1. Segmentasi di sini memakai aturan bisnis: frekuensi, recency, dan monetary.

![Peta segmentasi RFM: pangsa pelanggan, kontribusi GMV, dan profil CX](charts/chart4_rfm_segmentation.png)

*Gambar 4. Whale one-timer menyumbang 34,9% GMV. At-Risk one-timer adalah segmen terbesar (36,88%) dengan late rate tertinggi 11,88%.*

| Segmen | Pelanggan | Pangsa | GMV (R$) | Pangsa GMV | CLV rata-rata | Recency (hari) | Frekuensi | Review | Late rate | Kategori utama |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Champions & Loyal Repeat | 861 | 0,92% | 379.352,83 | 2,46% | 440,60 | 119,98 | 2,37 | 4,25 | 7,48% | bed_bath_table |
| Potential Loyalists (2×) | 1.940 | 2,08% | 485.601,79 | 3,15% | 250,31 | 265,56 | 2,00 | 4,18 | 6,80% | bed_bath_table |
| High-Value One-Timers (Whales) | 8.469 | 9,07% | 5.382.426,02 | 34,90% | 635,54 | 241,30 | 1,00 | 4,02 | 9,49% | health_beauty |
| Recent One-Timers (≤120 hari) | 21.581 | 23,12% | 2.435.555,23 | 15,79% | 112,86 | 60,87 | 1,00 | 4,30 | 6,32% | health_beauty |
| At-Risk One-Timers (121–300 hari) | 34.428 | 36,88% | 3.857.671,05 | 25,01% | 112,05 | 209,39 | 1,00 | 4,03 | 11,88% | bed_bath_table |
| Hibernating / Lost (>300 hari) | 26.079 | 27,93% | 2.883.856,73 | 18,70% | 110,58 | 424,80 | 1,00 | 4,23 | 4,44% | bed_bath_table |

Prioritas nilai: lindungi Whale (GMV besar, review 4,02, late rate 9,49%) dan konversi Recent One-Timers selagi recency masih 60,87 hari. At-Risk sudah lewat golden window dan punya late rate terburuk.

---

## 6. Driver Repeat, CX, dan Kategori Sticky

Kohort right-censored: pelanggan dengan jendela observasi ≥180 hari, cutoff `2018-03-02 15:00:37`. N eligible = **55.907**; true repeat >24 jam = **2,82%**; true repeat 180 hari = **1,95%**.

| Bucket review order #1 | Pelanggan | True repeat >24 jam | True repeat 180 hari | Repeat mentah |
| --- | --- | --- | --- | --- |
| 1–2 bintang | 7.366 | 2,21% | 1,68% | 3,71% |
| 3 bintang | 4.848 | 2,48% | 1,94% | 3,77% |
| 4–5 bintang | 43.283 | 2,99% | 2,01% | 4,06% |

| Status kirim order #1 | Pelanggan | True repeat >24 jam | True repeat 180 hari |
| --- | --- | --- | --- |
| Tepat waktu | 51.529 | 2,89% | 1,97% |
| Terlambat | 4.378 | 2,10% | 1,69% |

Uji chi-square: review rendah χ² = 11,3 (p = 0,000774); keterlambatan χ² = 8,76 (p = 0,003077). Arahnya konsisten dengan Proyek 1: CX buruk menekan peluang kembali.

![Kategori sticky dan odds ratio driver repeat](charts/chart5_repeat_drivers.png)

*Gambar 5. Fashion bags, pet shop, furniture, bed bath, dan sports adalah kategori dengan true repeat tertinggi. Review 1–2 bintang menurunkan odds repeat menjadi 0,77×.*

Logit repeat (N = 55.496, AUC = 0,5712, pseudo R² = 0,0068) — daya prediksi individual rendah, tetapi beberapa odds ratio signifikan:

| Fitur | Odds ratio | CI 95% | p |
| --- | --- | --- | --- |
| Review 1–2 bintang | 0,773 | 0,647 – 0,922 | 0,0043 |
| Review 3 bintang | 0,828 | 0,684 – 1,001 | 0,0512 |
| Order #1 terlambat | 0,853 | 0,679 – 1,072 | 0,173 |
| Domisili SP | 1,127 | 1,018 – 1,248 | 0,0217 |
| Bayar voucher | 1,262 | 0,981 – 1,623 | 0,0707 |
| Kategori fashion bags | 2,021 | 1,534 – 2,663 | 5,82e-07 |
| Kategori pet shop | 1,686 | 1,188 – 2,392 | 0,0035 |
| Kategori furniture decor | 1,520 | 1,265 – 1,826 | 7,72e-06 |
| Kategori bed bath table | 1,513 | 1,292 – 1,772 | 2,76e-07 |
| Kategori sports leisure | 1,410 | 1,186 – 1,677 | 0,000102 |

Secara keseluruhan, **35,4%** true repeat terjadi di kategori yang sama dan **67,6%** bersifat lintas kategori. Catatan: kedua pangsa ini tidak saling eksklusif pada grain pelanggan yang bisa punya lebih dari satu repeat.

| Metode bayar order #1 | Pelanggan | True repeat >24 jam | True repeat 180 hari | GMV pertama | Cicilan rata-rata |
| --- | --- | --- | --- | --- | --- |
| credit_card | 41.809 | 2,84% | 1,92% | 164,34 | 3,64 |
| boleto | 11.691 | 2,66% | 1,96% | 143,48 | 1,00 |
| voucher | 1.826 | 3,67% | 2,57% | 115,11 | 1,15 |
| debit_card | 580 | 2,24% | 1,90% | 104,78 | 1,00 |

Voucher punya true repeat tertinggi (3,67%), selaras dengan desain Skenario C.

---

## 7. CLV Prediktif 12 Bulan & Simulasi Intervensi

Validasi holdout BG/NBD: kalibrasi sampai 2018-02-28, holdout 26 minggu. Transaksi aktual **700**, prediksi **732,2**, error **+4,61%**.

Parameter full-sample: BG/NBD `r=0,016`, `α=9,6915`, `a=2,0154`, `b=0,3501`; Gamma-Gamma `p=4,4032`, `q=3,457`, `v=85,0189`; AOV populasi **R$ 152,37**.

![Prediksi CLV 12 bulan per segmen dan simulasi GMV inkremental](charts/chart6_clv_simulation.png)

*Gambar 6. Champions punya CLV forward tertinggi (R$ 20,99), tetapi Whale menyumbang total GMV prediksi terbesar di antara one-timer (R$ 59.733,47). Skenario A2 menambah R$ 174.115 GMV.*

| Segmen | Pelanggan | CLV historis | Transaksi ekspektasi 12 bln | AOV Gamma-Gamma | CLV 12 bln | Total GMV prediksi |
| --- | --- | --- | --- | --- | --- | --- |
| Champions & Loyal Repeat | 861 | 440,60 | 0,1189 | 203,60 | 20,99 | 18.072,26 |
| Potential Loyalists | 1.940 | 250,31 | 0,0338 | 162,15 | 4,28 | 8.310,88 |
| Whales | 8.469 | 635,54 | 0,0152 | 462,50 | 7,05 | 59.733,47 |
| Recent One-Timers | 21.581 | 112,86 | 0,0239 | 127,01 | 3,03 | 65.464,55 |
| At-Risk One-Timers | 34.428 | 112,05 | 0,0144 | 126,49 | 1,82 | 62.671,75 |
| Hibernating / Lost | 26.079 | 110,58 | 0,0093 | 125,55 | 1,17 | 30.511,06 |

Portofolio: CLV historis rata-rata **R$ 165,22**; CLV forward 12 bulan rata-rata **R$ 2,62**; total GMV forward **R$ 244.763,98**.

### What-if tahunan

Baseline tahunan: 71.693 pelanggan baru, GMV order pertama R$ 11.530.198,99, 6.697 Whale, 6.702 order pertama terlambat, 9.627 pelanggan review rendah, 25.521 pelanggan kategori sticky. AOV repeat keseluruhan R$ 148,48; AOV repeat Whale R$ 306,94.

| Skenario | Target pelanggan | Asumsi lift | Order inkremental | GMV inkremental (R$) | Break-even voucher (CM 20%) |
| --- | --- | --- | --- | --- | --- |
| A1 Golden Window CRM (+2 pp) | 30.050 | +2,0 pp pada Whale + Recent | 601 | 116.076,68 | 38,63 |
| A2 Golden Window CRM (+3 pp) | 30.050 | +3,0 pp pada Whale + Recent | 902 | 174.115,01 | 38,63 |
| B Proteksi SLA & CX order #1 | 6.739 | Pulihkan 70% shock review 1–2★ (+0,78 pp) | 53 | 7.804,70 | 29,70 |
| C Cross-sell 6 kategori sticky | 25.521 | +2,5 pp voucher lintas kategori | 638 | 94.733,60 | 29,70 |
| Program terpadu A1+B+C (75% net) | 71.693 | Gabungan setelah overlap | 969 | 163.961,23 | 33,84 |

Skenario B sengaja kecil secara GMV: ia melindungi probabilitas repeat, bukan menciptakan volume besar. Nilai strategisnya ada di sambungan ke Proyek 1 (late rate dan 1★).

---

## 8. Insights Bisnis & Rekomendasi

1. **Ukur retensi dengan `customer_unique_id` dan filter same-day.** Repeat 3,00% sudah rendah; true repeat 2,13% lebih jujur untuk KPI CRM.
2. **Jangan menunggu kohort “matang”.** Retensi M+1 0,483% berarti hampir semua nilai ada di order pertama. SLA dan review order #1 adalah kebijakan retensi.
3. **Jalankan CRM di jendela 90 hari** untuk 30.050 Whale + Recent One-Timers. Lift +2 pp pada skenario A1 menambah R$ 116.076,68 GMV dengan break-even voucher R$ 38,63 pada contribution margin 20%.
4. **Perlakukan Whale sebagai segmen akuisisi bernilai tinggi, bukan loyalist.** CLV historis R$ 635,54 tetapi ekspektasi transaksi 12 bulan hanya 0,0152. Tawarkan replenishment health_beauty dan proteksi CX.
5. **Cross-sell lebih besar daripada same-category replenishment.** 67,6% true repeat bersifat lintas kategori; fashion bags (OR 2,02) dan pet shop (OR 1,69) adalah pintu masuk sticky.
6. **Sambungkan ke Proyek 3.** Lift retensi +8% dipakai sebagai asumsi skenario Upside peramalan 12 minggu. Kapasitas gudang harus mengantisipasi baik promo maupun repeat.

---

## 9. Bedah Sintaks SQL & Python

<details>
<summary><strong>SQL 1 — True repeat dengan ROW_NUMBER dan LAG</strong></summary>

Berkas lengkap: [`sql/03_true_repeat_lag.sql`](sql/03_true_repeat_lag.sql) · skrip: [`src/01_audit_and_pareto.py`](src/01_audit_and_pareto.py)

```sql
ordered AS (
    SELECT customer_unique_id, order_id, purchase_ts,
           ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS rn,
           LAG(purchase_ts) OVER (PARTITION BY customer_unique_id ORDER BY purchase_ts, order_id) AS prev_ts
    FROM delivered_orders
)
SELECT
    SUM(CASE WHEN order_cnt >= 2 AND max_gap_hours > 24 THEN 1 ELSE 0 END) AS true_repeat_gt24h_customers
FROM cust_repeat_flags;
```

- **Tujuan Analitis:** memisahkan pecahan checkout same-day dari pembelian ulang yang sungguh-sungguh.
- **Cara Kerja:** `LAG(purchase_ts)` menghitung jeda antar order per `customer_unique_id`; flag true repeat mensyaratkan jeda maksimum >24 jam.
- **Target Output:** [`outputs/true_repeat_audit.csv`](outputs/true_repeat_audit.csv) dan blok `true_repeat` pada [`outputs/01_audit_summary.json`](outputs/01_audit_summary.json).

</details>

<details>
<summary><strong>SQL 2 — Matriks kohort dan cumulative revenue window</strong></summary>

Berkas lengkap: [`sql/05_cohort_retention_matrix.sql`](sql/05_cohort_retention_matrix.sql) · skrip: [`src/02_cohort_and_ipt.py`](src/02_cohort_and_ipt.py)

```sql
ROUND(SUM(a.gmv_in_month) OVER (
    PARTITION BY a.cohort_month ORDER BY a.month_offset
    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
) / s.cohort_size, 2) AS cum_rev_per_acq_cust
```

- **Tujuan Analitis:** mengukur retensi dan akumulasi revenue per pelanggan akuisisi pada offset M+0 sampai M+12.
- **Cara Kerja:** kohort = bulan order delivered pertama; `DATE_DIFF('month', ...)` membentuk offset; window kumulatif menghitung revenue per pelanggan tanpa self-join.
- **Target Output:** [`outputs/cohort_retention_matrix.csv`](outputs/cohort_retention_matrix.csv) dan [`outputs/cohort_weighted_curve.csv`](outputs/cohort_weighted_curve.csv).

</details>

<details>
<summary><strong>SQL 3 — Master RFM dengan ARG_MIN / ARG_MAX</strong></summary>

Berkas lengkap: [`sql/07_rfm_customer_master.sql`](sql/07_rfm_customer_master.sql) · skrip: [`src/03_rfm_and_drivers.py`](src/03_rfm_and_drivers.py)

```sql
ARG_MIN(d.main_category, d.purchase_ts) AS first_category,
ARG_MAX(d.main_category, d.order_gmv) AS top_category,
NTILE(5) OVER (ORDER BY recency_days DESC) AS r_score,
NTILE(5) OVER (ORDER BY monetary ASC) AS m_score
```

- **Tujuan Analitis:** membangun satu baris per pelanggan untuk recency, frequency, monetary, CX, dan kategori pertama.
- **Cara Kerja:** `ARG_MIN(..., purchase_ts)` mengambil atribut order pertama; `NTILE(5)` memberi skor R dan M; F diskor manual karena 97% pelanggan F=1.
- **Target Output:** basis segmentasi pada [`outputs/rfm_segments.csv`](outputs/rfm_segments.csv).

</details>

<details>
<summary><strong>SQL 4 — Pareto CLV dengan running sum</strong></summary>

Berkas lengkap: [`sql/04_pareto_clv.sql`](sql/04_pareto_clv.sql)

```sql
SUM(total_clv) OVER (ORDER BY total_clv DESC, customer_unique_id
                     ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cum_gmv,
NTILE(100) OVER (ORDER BY total_clv DESC, customer_unique_id) AS pct_bucket
```

- **Tujuan Analitis:** mengukur konsentrasi GMV pelanggan dari top 1% hingga 100%.
- **Cara Kerja:** pelanggan diurutkan dari CLV tertinggi; running sum membentuk kurva Pareto; `NTILE(100)` memotong persentil.
- **Target Output:** [`outputs/pareto_curve.csv`](outputs/pareto_curve.csv).

</details>

<details>
<summary><strong>Python — BG/NBD + Gamma-Gamma dan validasi holdout</strong></summary>

Skrip lengkap: [`src/04_clv_and_simulation.py`](src/04_clv_and_simulation.py)

```python
# Same-day splits collapsed into one shopping occasion (Fader-Hardie-Lee 2005)
q_tx = """
SELECT c.customer_unique_id,
       CAST(o.order_purchase_timestamp AS DATE) AS tx_date,
       SUM(oi.price + oi.freight_value) AS occasion_gmv
FROM orders o
JOIN customers c ON o.customer_id = c.customer_id
JOIN order_items oi ON o.order_id = oi.order_id
WHERE o.order_status = 'delivered'
GROUP BY 1, 2
"""
```

- **Tujuan Analitis:** menaksir transaksi dan nilai belanja 12 bulan ke depan, bukan hanya CLV historis.
- **Cara Kerja:** order same-day digabung menjadi satu occasion; BG/NBD menaksir P(alive) dan expected transactions; Gamma-Gamma menaksir AOV; holdout 26 minggu menguji error prediksi (+4,61%).
- **Target Output:** [`outputs/04_clv_sim_summary.json`](outputs/04_clv_sim_summary.json) dan [`outputs/clv_12m_by_segment.csv`](outputs/clv_12m_by_segment.csv).

</details>

---

## 10. Peta Berkas

| Jenis | Lokasi |
| --- | --- |
| Query SQL | [`sql/`](sql/) |
| Skrip Python portabel | [`src/`](src/) |
| Hasil terverifikasi | [`outputs/`](outputs/) |
| Grafik 300 DPI | [`charts/`](charts/) |

Lanjut ke [Proyek 3 — Demand Forecasting & Revenue Prediction](../03-demand-forecasting-revenue/README.md).
