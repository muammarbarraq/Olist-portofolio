# Portofolio Analitik Data — Olist Brazilian E-Commerce

**Mu'ammar Barraq Alghozi**  
Marketplace S&OP & Growth Intelligence · DuckDB SQL + Python

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB SQL](https://img.shields.io/badge/DuckDB-SQL-FFF000?logo=duckdb&logoColor=black)](https://duckdb.org/)
[![Statsmodels](https://img.shields.io/badge/Statsmodels-Causal%20%26%20ETS-4C72B0)](https://www.statsmodels.org/)
[![Scikit-learn](https://img.shields.io/badge/Scikit--learn-ML%20Forecast-F7931E?logo=scikitlearn&logoColor=white)](https://scikit-learn.org/)
[![Olist Dataset](https://img.shields.io/badge/Dataset-Olist%20Brazilian%20E--Commerce-00A86B)](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
[![MIT License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Portofolio ini merangkum tiga studi kasus mendalam pada dataset publik **Olist Brazilian E-Commerce** (99.441 pesanan, 15 Sep 2016 – 29 Agu 2018). Setiap angka di halaman ini diambil dari berkas JSON/CSV terverifikasi di folder `outputs/` masing-masing proyek. Seluruh presentasi memakai fitur native GitHub: Markdown, tabel, diagram Mermaid, alert, grafik PNG 300 DPI, serta blok `<details>` untuk SQL dan Python.

---

## Ringkasan Eksekutif

Tiga proyek disusun sebagai satu sistem **Marketplace S&OP & Growth Intelligence**:

1. **[Proyek 1 — Supply Chain, Delivery Optimization & Causal Review Impact](01-supply-chain-causal-review/README.md)** mengukur lead time end-to-end, koridor logistik, dan dampak kausal keterlambatan terhadap skor review.
2. **[Proyek 2 — Customer Lifetime Value & Retention Intelligence](02-clv-retention-intelligence/README.md)** mengaudit repeat purchase sejati, kohort, RFM, dan CLV 12 bulan, lalu menghubungkan friksi CX dari Proyek 1 ke peluang retensi.
3. **[Proyek 3 — Demand Forecasting & Revenue Prediction](03-demand-forecasting-revenue/README.md)** membersihkan deret waktu, membandingkan 6 model peramalan, memetakan ABC-XYZ, dan menyusun skenario kapasitas 12 minggu menjelang Black Friday 2018.

Alur keputusannya berurutan: perbaiki janji kirim dan SLA seller → lindungi pengalaman order pertama → ramalkan permintaan agar kapasitas gudang dan kurir siap sebelum lonjakan.

> [!IMPORTANT]
> Keterlambatan 8,2% pesanan menurunkan skor review dari 4,2935 menjadi 2,563. Efek kausal terkontrol adalah **−1,7127 bintang**. Di sisi pertumbuhan, hanya **2,13%** pelanggan delivered yang benar-benar repeat (>24 jam). Peramalan GMV harian terbaik pada holdout 11 minggu adalah **Holt-Winters ETS (Damped)** dengan WAPE **18,43%**.

---

## Arsitektur Pipeline

```mermaid
flowchart LR
    A["9 CSV Olist<br/>data/raw"] --> B["scripts/setup_duckdb.py"]
    B --> C["data/olist_clean.duckdb"]
    C --> D["DuckDB SQL<br/>CTE + Window Functions"]
    D --> E["Python<br/>Statsmodels / SciPy / Scikit-learn"]
    E --> F["outputs JSON/CSV terverifikasi"]
    F --> G["charts PNG 300 DPI"]

    D --> P1["Proyek 1<br/>Logistics & CX"]
    P1 --> P2["Proyek 2<br/>Retention & CLV"]
    P2 --> P3["Proyek 3<br/>Forecasting & Capacity"]
    P1 -.-> P3
```

Pipeline bersifat hibrida: SQL DuckDB menyiapkan grain order, pelanggan, dan deret waktu; Python menjalankan regresi kausal, BG/NBD + Gamma-Gamma, STL, serta horse-race 6 model. Hasil numerik disimpan sebagai CSV/JSON agar recruiter dapat menelusuri setiap tabel tanpa menjalankan ulang seluruh notebook.

---

## Tabel Dampak Lintas Proyek

| Proyek | Pertanyaan bisnis | Metrik headline terverifikasi | Tautan |
| --- | --- | --- | --- |
| 1. Supply Chain & Causal Review | Di mana lead time pecah, dan seberapa mahal keterlambatan bagi CX? | 95.082 order bersih; late rate **8,2%**; transit kurir **9,36 hari** (74% lead time); late vs on-time review **2,563 vs 4,2935**; ATE **−1,7127★**; skenario gabungan menghindari **1.482** order terlambat | [Buka studi kasus](01-supply-chain-causal-review/README.md) |
| 2. CLV & Retention | Siapa yang kembali, kapan jendela CRM, dan berapa nilai 12 bulan? | 93.358 pelanggan delivered; true repeat **2,13%**; retensi M+1 **0,483%**; Whale 9,07% pelanggan menyumbang **34,9%** GMV; CLV forward 12 bulan portofolio **R$ 244.763,98** | [Buka studi kasus](02-clv-retention-intelligence/README.md) |
| 3. Demand Forecasting | Berapa GMV 12 minggu ke depan, dan model mana yang paling akurat? | Jendela bersih 588 hari / 84 minggu; GMV **R$ 15.216.408,28**; ETS WAPE harian **18,43%** / mingguan **14,66%**; base case 12 minggu **R$ 3.499.301,28** | [Buka studi kasus](03-demand-forecasting-revenue/README.md) |

---

## Navigasi Studi Kasus

| Folder | Isi | Grafik |
| --- | --- | --- |
| [`01-supply-chain-causal-review/`](01-supply-chain-causal-review/README.md) | Audit timestamp, dekomposisi lead time, koridor Haversine, OLS/logit HC3, stratified matching, simulasi SLA & hub | 6 PNG |
| [`02-clv-retention-intelligence/`](02-clv-retention-intelligence/README.md) | True-repeat audit, Pareto CLV, kohort M+0–M+12, IPT `LAG()`, RFM, logit driver, BG/NBD | 6 PNG |
| [`03-demand-forecasting-revenue/`](03-demand-forecasting-revenue/README.md) | Boundary hygiene, STL, kalender Brasil, backtest 6 model, ABC-XYZ, 3 skenario 12 minggu | 6 PNG |

Setiap folder proyek berisi `README.md` studi kasus, `charts/`, `sql/`, `src/`, dan `outputs/`.

---

## Cara Menjalankan Ulang (Reproducibility)

Lingkungan yang dipakai: Python 3.10+ dan DuckDB. Dataset mentah **tidak** di-commit; skrip setup mengunduh 9 CSV autentik Olist lalu membangun `data/olist_clean.duckdb`.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/setup_duckdb.py
```

Setelah database siap, jalankan pipeline per proyek. Contoh Proyek 1:

```bash
python 01-supply-chain-causal-review/src/01_audit_and_leadtime.py
python 01-supply-chain-causal-review/src/02_logistics_corridors.py
python 01-supply-chain-causal-review/src/03_causal_review_modeling.py
python 01-supply-chain-causal-review/src/04_seller_sla_and_simulation.py
python 01-supply-chain-causal-review/src/05_generate_charts.py
```

Urutan yang sama berlaku untuk `02-clv-retention-intelligence/src/` dan `03-demand-forecasting-revenue/src/`. Query SQL mandiri ada di folder `sql/` masing-masing proyek dan dapat dijalankan langsung di DuckDB CLI:

```bash
duckdb data/olist_clean.duckdb < 01-supply-chain-causal-review/sql/02_leadtime_decomposition.sql
```

> [!TIP]
> Folder `outputs/` sudah berisi hasil terverifikasi. Recruiter dapat membaca tabel dan grafik tanpa mengunduh 120 MB CSV. Menjalankan ulang skrip akan menimpa `outputs/` dengan hasil baru dari database lokal.

`scripts/setup_duckdb.py` melakukan tiga hal: mengunduh CSV ke `data/raw/`, membangun tabel analitik (`orders`, `order_items`, `customers`, `sellers`, `payments`, `products` + `category_en`, `reviews` satu baris per order, `geo_agg`), lalu menulis `data/olist_clean.duckdb`.

---

## Sumber Data & Catatan Metodologi

- Dataset: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), dicerminkan di [olist/work-at-olist-data](https://github.com/olist/work-at-olist-data).
- Grain pelanggan memakai `customer_unique_id`, karena `customer_id` unik per order.
- Order delivered dengan timestamp tidak lengkap atau tidak kronologis dikeluarkan dari analisis operasional Proyek 1 (tersisa 95.082 order bersih).
- Proyek 3 memotong ekor kiri sebelum 2017-01-09 dan ekor kanan setelah 2018-08-19 agar deret waktu tidak bias oleh ramp-up dan cutoff ekstraksi.
- Semua simulasi what-if bersifat skenario terkontrol, bukan eksperimen lapangan.

---

## Lisensi

Kode dan dokumentasi portofolio ini dirilis di bawah [MIT License](LICENSE). Hak cipta 2026 Mu'ammar Barraq Alghozi. Dataset Olist tetap mengikuti lisensi aslinya (CC BY-NC-SA 4.0).
