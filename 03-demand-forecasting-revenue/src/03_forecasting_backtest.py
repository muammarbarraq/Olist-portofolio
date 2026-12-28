import os
import json
import warnings
import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import ExponentialSmoothing
from statsmodels.tsa.statespace.sarimax import SARIMAX
from statsmodels.stats.diagnostic import acorr_ljungbox
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import Pipeline
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

warnings.filterwarnings("ignore")


from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_DIR.parent
DB_PATH = REPO_ROOT / "data" / "olist_clean.duckdb"
OUT_DIR = PROJECT_DIR / "outputs"
CHART_DIR = PROJECT_DIR / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CHART_DIR.mkdir(parents=True, exist_ok=True)

daily = pd.read_csv(OUT_DIR / "daily_stl.csv", parse_dates=["order_date"])
daily = daily.sort_values("order_date").reset_index(drop=True)

# Metric suite
def calc_metrics(y_true, y_pred):
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    err = y_true - y_pred
    mae = np.mean(np.abs(err))
    rmse = np.sqrt(np.mean(err ** 2))
    mape = 100.0 * np.mean(np.abs(err) / np.maximum(y_true, 1e-6))
    wape = 100.0 * np.sum(np.abs(err)) / np.sum(y_true)
    smape = 100.0 * np.mean(2.0 * np.abs(err) / (np.abs(y_true) + np.abs(y_pred) + 1e-6))
    bias_pct = 100.0 * np.sum(y_pred - y_true) / np.sum(y_true)
    return {
        "MAE": round(float(mae), 2),
        "RMSE": round(float(rmse), 2),
        "MAPE": round(float(mape), 2),
        "WAPE": round(float(wape), 2),
        "sMAPE": round(float(smape), 2),
        "Bias_pct": round(float(bias_pct), 2),
    }

# Calendar & exogenous event flags (known in advance / deterministic calendar + documented macro shocks)
def add_calendar_exog(df):
    d = df.copy()
    dt = d["order_date"]
    d["t_idx"] = np.arange(len(d), dtype=float)
    d["log_t"] = np.log1p(d["t_idx"])
    d["dow"] = dt.dt.isocalendar().day.astype(int)  # 1=Mon..7=Sun
    d["dom"] = dt.dt.day.astype(int)
    d["dow_sin"] = np.sin(2 * np.pi * d["dow"] / 7.0)
    d["dow_cos"] = np.cos(2 * np.pi * d["dow"] / 7.0)
    d["dow_sin2"] = np.sin(4 * np.pi * d["dow"] / 7.0)
    d["dow_cos2"] = np.cos(4 * np.pi * d["dow"] / 7.0)
    d["dom_sin"] = np.sin(2 * np.pi * d["dom"] / 31.0)
    d["dom_cos"] = np.cos(2 * np.pi * d["dom"] / 31.0)
    d["is_weekend"] = (d["dow"] >= 6).astype(float)
    d["is_mon_tue"] = (d["dow"].isin([1, 2])).astype(float)
    d["is_payday_early"] = (d["dom"] <= 10).astype(float)
    d["is_late_month"] = (d["dom"] >= 21).astype(float)
    d["is_black_friday"] = (dt == pd.Timestamp("2017-11-24")).astype(float)
    d["is_cyber_week"] = ((dt >= pd.Timestamp("2017-11-25")) & (dt <= pd.Timestamp("2017-11-30"))).astype(float)
    d["is_late_dec_dip"] = ((dt >= pd.Timestamp("2017-12-15")) & (dt <= pd.Timestamp("2017-12-31"))).astype(float)
    d["is_carnival"] = ((dt >= pd.Timestamp("2018-02-09")) & (dt <= pd.Timestamp("2018-02-14"))).astype(float)
    d["is_pre_mothers"] = ((dt >= pd.Timestamp("2018-05-01")) & (dt <= pd.Timestamp("2018-05-12"))).astype(float)
    d["is_truckers_strike"] = ((dt >= pd.Timestamp("2018-05-21")) & (dt <= pd.Timestamp("2018-05-31"))).astype(float)
    return d

daily = add_calendar_exog(daily)

# Strict temporal holdout split:
# Train: 2017-01-09 to 2018-06-03 (73 complete weeks = 511 days)
# Test:  2018-06-04 to 2018-08-19 (11 complete post-strike weeks = 77 days)
SPLIT_DATE = pd.Timestamp("2018-06-04")
train_df = daily[daily["order_date"] < SPLIT_DATE].copy().reset_index(drop=True)
test_df = daily[daily["order_date"] >= SPLIT_DATE].copy().reset_index(drop=True)

print(f"Train: {train_df['order_date'].min().date()} to {train_df['order_date'].max().date()} ({len(train_df)} days, {len(train_df)//7} weeks)")
print(f"Test:  {test_df['order_date'].min().date()} to {test_df['order_date'].max().date()} ({len(test_df)} days, {len(test_df)//7} weeks)")

# Helper: clean shock-adjusted series for univariate ETS (winsorize Black Friday, Cyber Week, & Truckers' Strike in TRAIN ONLY)
def clean_series_for_ets(tr_df, col="delivered_gmv"):
    s = tr_df[col].copy().astype(float)
    shock_mask = (tr_df["is_black_friday"] == 1) | (tr_df["is_cyber_week"] == 1) | (tr_df["is_truckers_strike"] == 1)
    # Replace shock days with trailing 28-day rolling median (strictly causal, no future leak)
    roll_med = s.shift(1).rolling(28, min_periods=7).median()
    s.loc[shock_mask] = roll_med.loc[shock_mask]
    return s

# Feature builder for ML models (strictly causal lags, recursive multi-step prediction!)
EXOG_COLS = [
    "is_black_friday", "is_cyber_week", "is_late_dec_dip",
    "is_carnival", "is_pre_mothers", "is_truckers_strike",
    "is_payday_early", "is_late_month"
]

ML_FEATS = [
    "lag_7", "lag_14", "lag_21", "lag_28",
    "roll_mean_7", "roll_mean_28", "roll_std_14",
    "dow_sin", "dow_cos", "dow_sin2", "dow_cos2",
    "dom_sin", "dom_cos", "is_weekend", "is_mon_tue",
    "is_payday_early", "is_late_month",
    "is_black_friday", "is_cyber_week", "is_late_dec_dip",
    "is_carnival", "is_pre_mothers", "is_truckers_strike",
    "log_t"
]

def build_ml_train_frame(tr_df, target_col="delivered_gmv"):
    d = tr_df.copy()
    # Use shock-cleaned history for lags so Black Friday / Strike don't corrupt lag features of following weeks
    y_hist = clean_series_for_ets(d, target_col)
    d["lag_7"] = y_hist.shift(7)
    d["lag_14"] = y_hist.shift(14)
    d["lag_21"] = y_hist.shift(21)
    d["lag_28"] = y_hist.shift(28)
    d["roll_mean_7"] = y_hist.shift(7).rolling(7).mean()
    d["roll_mean_28"] = y_hist.shift(7).rolling(28).mean()
    d["roll_std_14"] = y_hist.shift(7).rolling(14).std()
    d = d.iloc[35:].copy().reset_index(drop=True)
    return d

def recursive_ml_forecast(model, tr_df, te_df, target_col="delivered_gmv"):
    # Maintain history buffer of shock-cleaned training actuals, then append predictions step-by-step
    hist = list(clean_series_for_ets(tr_df, target_col).values)
    preds = []
    for i in range(len(te_df)):
        row = te_df.iloc[i].copy()
        n = len(hist)
        row["lag_7"] = hist[n - 7]
        row["lag_14"] = hist[n - 14]
        row["lag_21"] = hist[n - 21]
        row["lag_28"] = hist[n - 28]
        row["roll_mean_7"] = float(np.mean(hist[n - 14 : n - 7]))
        row["roll_mean_28"] = float(np.mean(hist[n - 35 : n - 7]))
        row["roll_std_14"] = float(np.std(hist[n - 21 : n - 7], ddof=1))
        X_step = pd.DataFrame([row[ML_FEATS].values], columns=ML_FEATS)
        yhat = max(0.0, float(model.predict(X_step)[0]))
        preds.append(yhat)
        hist.append(yhat)
    return np.array(preds)

def fit_and_predict_all(tr_df, te_df, target_col="delivered_gmv"):
    h = len(te_df)
    preds = {}

    # 1. Seasonal Naive (4-week trailing same-DOW average from clean history — fair baseline)
    clean_y = clean_series_for_ets(tr_df, target_col)
    tr_tmp = tr_df[["dow"]].copy()
    tr_tmp["y"] = clean_y.values
    last28 = tr_tmp.iloc[-28:]
    dow_map = last28.groupby("dow")["y"].mean().to_dict()
    preds["Seasonal Naive (DOW)"] = te_df["dow"].map(dow_map).values

    # 2. Holt-Winters ETS (Damped Additive Trend + Additive Weekly Seasonality)
    ets_mod = ExponentialSmoothing(
        clean_y.values,
        trend="add",
        damped_trend=True,
        seasonal="add",
        seasonal_periods=7,
        initialization_method="estimated"
    ).fit(optimized=True)
    preds["Holt-Winters ETS (Damped)"] = np.maximum(0.0, ets_mod.forecast(h))

    # 3. SARIMAX(1,1,1)x(1,0,1,7) with Exogenous Event & Payday Dummies
    sarimax_mod = SARIMAX(
        tr_df[target_col].values,
        exog=tr_df[EXOG_COLS].values,
        order=(1, 1, 1),
        seasonal_order=(1, 0, 1, 7),
        enforce_stationarity=False,
        enforce_invertibility=False
    ).fit(disp=False, maxiter=200)
    preds["SARIMAX + Exog"] = np.maximum(0.0, sarimax_mod.forecast(steps=h, exog=te_df[EXOG_COLS].values))

    # 4. Ridge Regression (Regularized Linear ML, recursive multi-step)
    ml_tr = build_ml_train_frame(tr_df, target_col)
    ridge_pipe = Pipeline([
        ("scaler", StandardScaler()),
        ("ridge", Ridge(alpha=50.0))
    ])
    ridge_pipe.fit(ml_tr[ML_FEATS], ml_tr[target_col])
    preds["Ridge Regression (ML)"] = recursive_ml_forecast(ridge_pipe, tr_df, te_df, target_col)

    # 5. HistGradientBoostingRegressor (Tree-Based ML, recursive multi-step)
    hgb_mod = HistGradientBoostingRegressor(
        max_iter=150,
        max_depth=4,
        learning_rate=0.04,
        min_samples_leaf=15,
        l2_regularization=2.0,
        random_state=42
    )
    hgb_mod.fit(ml_tr[ML_FEATS], ml_tr[target_col])
    preds["HistGradientBoosting (ML)"] = recursive_ml_forecast(hgb_mod, tr_df, te_df, target_col)

    # 6. Ensemble (50% SARIMAX + 50% Ridge — or ETS + Ridge, let's check!)
    preds["Hybrid Ensemble (ETS+Ridge)"] = 0.5 * preds["Holt-Winters ETS (Damped)"] + 0.5 * preds["Ridge Regression (ML)"]

    return preds, {"ets": ets_mod, "sarimax": sarimax_mod, "ridge": ridge_pipe, "hgb": hgb_mod, "ml_tr": ml_tr}

# Run primary 11-week (77-day) Multi-Step Holdout on Daily Delivered GMV
preds_gmv, models_gmv = fit_and_predict_all(train_df, test_df, "delivered_gmv")

# Also run on Daily Delivered Orders for completeness
preds_ord, _ = fit_and_predict_all(train_df, test_df, "orders")

print("\n=== PRIMARY HOLDOUT (11 WEEKS / 77 DAYS: 2018-06-04 to 2018-08-19) — DAILY GMV ===")
daily_results = []
weekly_results = []
test_eval = test_df[["order_date", "week_start", "delivered_gmv", "orders"]].copy()

for name, yhat in preds_gmv.items():
    test_eval[name] = np.round(yhat, 2)
    m_d = calc_metrics(test_df["delivered_gmv"].values, yhat)
    m_d["Model"] = name
    daily_results.append(m_d)

    # Aggregate to Weekly GMV (11 complete weeks)
    wk_df = test_eval.groupby("week_start")[["delivered_gmv", name]].sum()
    m_w = calc_metrics(wk_df["delivered_gmv"].values, wk_df[name].values)
    m_w["Model"] = name
    weekly_results.append(m_w)

daily_res_df = pd.DataFrame(daily_results)[["Model", "WAPE", "MAPE", "sMAPE", "MAE", "RMSE", "Bias_pct"]].sort_values("WAPE")
weekly_res_df = pd.DataFrame(weekly_results)[["Model", "WAPE", "MAPE", "sMAPE", "MAE", "RMSE", "Bias_pct"]].sort_values("WAPE")

print(daily_res_df.to_string(index=False))
print("\n=== PRIMARY HOLDOUT — AGGREGATED WEEKLY GMV (11 WEEKS) ===")
print(weekly_res_df.to_string(index=False))

# Also evaluate Daily Orders holdout
ord_results = []
for name, yhat in preds_ord.items():
    m_o = calc_metrics(test_df["orders"].values, yhat)
    m_o["Model"] = name
    ord_results.append(m_o)
ord_res_df = pd.DataFrame(ord_results)[["Model", "WAPE", "MAPE", "sMAPE", "MAE", "RMSE", "Bias_pct"]].sort_values("WAPE")
print("\n=== PRIMARY HOLDOUT — DAILY ORDERS (77 DAYS) ===")
print(ord_res_df.to_string(index=False))

# Rolling-Origin Expanding-Window Cross-Validation (4 folds x 4-week horizons in 2018: Feb, Mar, Apr, Jun/Jul)
cv_folds = [
    ("Fold 1 (Feb 2018)", "2018-02-05", "2018-03-04"),
    ("Fold 2 (Mar 2018)", "2018-03-05", "2018-04-01"),
    ("Fold 3 (Apr 2018)", "2018-04-02", "2018-04-29"),
    ("Fold 4 (Jul 2018)", "2018-07-02", "2018-07-29"),
]
cv_rows = []
for fold_name, s_dt, e_dt in cv_folds:
    tr_f = daily[daily["order_date"] < pd.Timestamp(s_dt)].copy().reset_index(drop=True)
    te_f = daily[(daily["order_date"] >= pd.Timestamp(s_dt)) & (daily["order_date"] <= pd.Timestamp(e_dt))].copy().reset_index(drop=True)
    p_f, _ = fit_and_predict_all(tr_f, te_f, "delivered_gmv")
    for m_name, yhat in p_f.items():
        mt = calc_metrics(te_f["delivered_gmv"].values, yhat)
        cv_rows.append({"Fold": fold_name, "Model": m_name, "WAPE": mt["WAPE"], "MAPE": mt["MAPE"], "RMSE": mt["RMSE"]})

cv_df = pd.DataFrame(cv_rows)
cv_summary = cv_df.groupby("Model").agg(
    CV_Mean_WAPE=("WAPE", "mean"),
    CV_Std_WAPE=("WAPE", "std"),
    CV_Mean_MAPE=("MAPE", "mean"),
    CV_Mean_RMSE=("RMSE", "mean"),
).round(2).sort_values("CV_Mean_WAPE").reset_index()
print("\n=== ROLLING-ORIGIN 4-FOLD CV (4-WEEK HORIZONS) — DAILY GMV ===")
print(cv_summary.to_string(index=False))

# Feature Importance (Standardized Ridge Coefficients & Permutation Importance on HGB)
ridge_coefs = models_gmv["ridge"].named_steps["ridge"].coef_
ridge_imp = pd.DataFrame({
    "feature": ML_FEATS,
    "std_coef": np.round(ridge_coefs, 2),
    "abs_coef": np.round(np.abs(ridge_coefs), 2)
}).sort_values("abs_coef", ascending=False)
print("\n=== TOP 12 RIDGE STANDARDIZED COEFFICIENTS ===")
print(ridge_imp.head(12).to_string(index=False))

# Permutation importance of HGB on training (or clean test features)
ml_tr_df = models_gmv["ml_tr"]
perm = permutation_importance(models_gmv["hgb"], ml_tr_df[ML_FEATS], ml_tr_df["delivered_gmv"], n_repeats=15, random_state=42, scoring="neg_mean_absolute_error")
hgb_imp = pd.DataFrame({
    "feature": ML_FEATS,
    "perm_mae_impact": np.round(perm.importances_mean, 2),
}).sort_values("perm_mae_impact", ascending=False)
print("\n=== TOP 10 HGB PERMUTATION IMPORTANCE (MAE IMPACT, R$) ===")
print(hgb_imp.head(10).to_string(index=False))

# Residual Diagnostics on Winning Model
best_model_name = daily_res_df.iloc[0]["Model"]
best_resid = test_df["delivered_gmv"].values - preds_gmv[best_model_name]
lb_test = acorr_ljungbox(best_resid, lags=[7, 14], return_df=True)
print(f"\n=== RESIDUAL DIAGNOSTICS FOR WINNING MODEL: {best_model_name} ===")
print(f"Mean Residual: R$ {np.mean(best_resid):,.2f} | Std Residual: R$ {np.std(best_resid):,.2f} | Median: R$ {np.median(best_resid):,.2f}")
print(f"Ljung-Box lag 7 p-value: {lb_test.loc[7, 'lb_pvalue']:.4f} | lag 14 p-value: {lb_test.loc[14, 'lb_pvalue']:.4f}")

# Save all outputs
test_eval.to_csv(OUT_DIR / "holdout_predictions_daily.csv", index=False)
daily_res_df.to_csv(OUT_DIR / "backtest_daily_gmv.csv", index=False)
weekly_res_df.to_csv(OUT_DIR / "backtest_weekly_gmv.csv", index=False)
ord_res_df.to_csv(OUT_DIR / "backtest_daily_orders.csv", index=False)
cv_df.to_csv(OUT_DIR / "cv_fold_details.csv", index=False)
cv_summary.to_csv(OUT_DIR / "cv_summary.csv", index=False)
ridge_imp.to_csv(OUT_DIR / "ridge_feature_importance.csv", index=False)
hgb_imp.to_csv(OUT_DIR / "hgb_feature_importance.csv", index=False)

summary = {
    "train_start": str(train_df["order_date"].min().date()),
    "train_end": str(train_df["order_date"].max().date()),
    "train_days": int(len(train_df)),
    "test_start": str(test_df["order_date"].min().date()),
    "test_end": str(test_df["order_date"].max().date()),
    "test_days": int(len(test_df)),
    "test_weeks": int(len(test_df) // 7),
    "best_daily_model": best_model_name,
    "best_weekly_model": weekly_res_df.iloc[0]["Model"],
    "daily_metrics": daily_res_df.to_dict(orient="records"),
    "weekly_metrics": weekly_res_df.to_dict(orient="records"),
    "order_metrics": ord_res_df.to_dict(orient="records"),
    "cv_summary": cv_summary.to_dict(orient="records"),
    "residual_diagnostics": {
        "model": best_model_name,
        "mean_resid": round(float(np.mean(best_resid)), 2),
        "std_resid": round(float(np.std(best_resid)), 2),
        "median_resid": round(float(np.median(best_resid)), 2),
        "p10_resid": round(float(np.percentile(best_resid, 10)), 2),
        "p90_resid": round(float(np.percentile(best_resid, 90)), 2),
        "ljung_box_lag7_p": round(float(lb_test.loc[7, "lb_pvalue"]), 4),
        "ljung_box_lag14_p": round(float(lb_test.loc[14, "lb_pvalue"]), 4),
    }
}
with open(OUT_DIR / "03_backtest_summary.json", "w") as f:
    json.dump(summary, f, indent=2)
print("Saved 03_backtest_summary.json successfully.")
