"""Short-term modal price forecasting for one crop at one mandi.

Approach
--------
* Build a daily series (avg modal price across varieties). Gaps of up to 7
  days are linearly interpolated; longer gaps break the series.
* Feature set: lags (1,2,3,7,14), 7/30-day rolling mean, 7-day rolling std,
  month, day-of-week, season (kharif/rabi/zaid), cyclic day-of-year and the
  7-day mean of arrivals when arrivals are reported.
* Target: next-day % change (tree models cannot extrapolate price *levels*).
* Candidates: Random Forest, XGBoost, ARIMA(1,1,1) and a naive "last price"
  baseline. Each is scored with rolling-origin, multi-step (recursive)
  validation on the most recent data; the model with the lowest MAPE wins.
* Uncertainty band: 10th-90th percentile of validation % errors at each
  horizon, applied to the final forecast.
* A forecast is only published when there is enough data, the data is
  recent, and the winning MAPE is under FORECAST_MAX_MAPE. Otherwise the API
  returns a clear "insufficient data / low accuracy" status.
"""
from __future__ import annotations

import logging
import warnings
from datetime import timedelta

import numpy as np
import pandas as pd
from django.conf import settings

from django.utils import timezone

from market.models import DailyPrice, ForecastRun, Prediction
from market.services import clean

log = logging.getLogger(__name__)

HORIZON = 15
MAX_GAP_DAYS = 7
STALE_DAYS = 21
LAGS = (1, 2, 3, 7, 14)

try:  # optional dependency
    from xgboost import XGBRegressor
except Exception:  # pragma: no cover
    XGBRegressor = None


def load_series(crop, mandi) -> pd.DataFrame:
    qs = clean.in_band(DailyPrice.objects.filter(crop=crop, mandi=mandi), crop.id, "modal")
    rows = qs.values("date", "modal").order_by("date")
    df = pd.DataFrame.from_records(rows)
    if df.empty:
        return df
    df = df.rename(columns={"modal": "price"})
    df["date"] = pd.to_datetime(df["date"])
    df["price"] = df["price"].astype(float)
    df["arrivals"] = np.nan  # arrivals are not reported by the daily data.gov.in feed
    df = df.set_index("date").asfreq("D")
    df["reported"] = df["price"].notna()
    # Use only the latest contiguous segment (gaps <= MAX_GAP_DAYS).
    reported_dates = df.index[df["reported"]]
    gaps = np.diff(reported_dates.values).astype("timedelta64[D]").astype(int)
    breaks = np.where(gaps > MAX_GAP_DAYS)[0]
    if len(breaks):
        df = df.loc[reported_dates[breaks[-1] + 1] :]
    df["price"] = df["price"].interpolate(limit=MAX_GAP_DAYS, limit_area="inside")
    df["arrivals"] = df["arrivals"].interpolate(limit=MAX_GAP_DAYS, limit_area="inside")
    return df.dropna(subset=["price"])


def _season(month: int) -> int:
    if month in (6, 7, 8, 9, 10):
        return 0  # kharif
    if month in (11, 12, 1, 2, 3):
        return 1  # rabi
    return 2  # zaid


def _features_at(prices: np.ndarray, t: int, ts: pd.Timestamp, arr_ma7: float | None) -> list[float]:
    """Features for predicting day t+1 using information up to and including t."""
    p = prices
    f = [p[t - (l - 1)] / p[t] - 1 for l in LAGS[1:]]  # relative lags
    w7, w30 = p[max(0, t - 6) : t + 1], p[max(0, t - 29) : t + 1]
    f += [
        w7.mean() / p[t] - 1,
        w30.mean() / p[t] - 1,
        w7.std() / p[t],
        p[t] / p[t - 1] - 1,
    ]
    nxt = ts + timedelta(days=1)
    doy = nxt.dayofyear
    f += [nxt.month, nxt.dayofweek, _season(nxt.month), np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)]
    if arr_ma7 is not None:
        f.append(arr_ma7)
    return f


def _design(df: pd.DataFrame, use_arrivals: bool):
    p = df["price"].to_numpy()
    arr = df["arrivals"].rolling(7, min_periods=1).mean().to_numpy() if use_arrivals else None
    X, y = [], []
    start = max(LAGS) + 1
    for t in range(start, len(p) - 1):
        X.append(_features_at(p, t, df.index[t], None if arr is None else float(np.nan_to_num(arr[t]))))
        y.append(p[t + 1] / p[t] - 1)
    return np.array(X), np.array(y)


class TreeModel:
    def __init__(self, kind, use_arrivals):
        self.kind, self.use_arrivals = kind, use_arrivals
        if kind == "random_forest":
            from sklearn.ensemble import RandomForestRegressor

            # n_jobs=1: recursive forecasting calls predict() once per step and
            # a process pool per call is far slower than single-threaded trees.
            self.m = RandomForestRegressor(n_estimators=150, min_samples_leaf=3, max_features=0.6, random_state=42, n_jobs=1)
        else:
            self.m = XGBRegressor(
                n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                reg_lambda=1.0, random_state=42, n_jobs=1,
            )

    def fit(self, df):
        X, y = _design(df, self.use_arrivals)
        self.m.fit(X, y)
        return self

    def forecast(self, df, horizon):
        return self.forecast_many([df], horizon)[0]

    def forecast_many(self, dfs, horizon):
        """Recursive multi-step forecast for several histories at once: one
        predict() call per step instead of one per step per history."""
        paths = [list(df["price"].to_numpy()) for df in dfs]
        starts = [df.index[-1] for df in dfs]
        arrs = [
            float(np.nan_to_num(df["arrivals"].rolling(7, min_periods=1).mean().iloc[-1])) if self.use_arrivals else None
            for df in dfs
        ]
        for h in range(horizon):
            X = np.array([
                _features_at(np.asarray(p), len(p) - 1, s + timedelta(days=h), a)
                for p, s, a in zip(paths, starts, arrs)
            ])
            r = np.clip(self.m.predict(X), -0.25, 0.25)
            for p, ri in zip(paths, r):
                p.append(p[-1] * (1 + float(ri)))
        return np.array([p[-horizon:] for p in paths])


class ArimaModel:
    kind = "arima"

    def fit(self, df):
        from statsmodels.tsa.arima.model import ARIMA

        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            self.res = ARIMA(np.log(df["price"].to_numpy()), order=(1, 1, 1)).fit()
        return self

    def forecast(self, df, horizon):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = self.res.apply(np.log(df["price"].to_numpy()))
            return np.exp(res.forecast(horizon))


class NaiveModel:
    kind = "naive"

    def fit(self, df):
        return self

    def forecast(self, df, horizon):
        return np.repeat(df["price"].iloc[-1], horizon)


def _candidates(use_arrivals):
    c = [lambda: TreeModel("random_forest", use_arrivals)]
    if XGBRegressor is not None:
        c.append(lambda: TreeModel("xgboost", use_arrivals))
    c.append(ArimaModel)
    return c


# A model must not be much worse than "tomorrow = today" to be worth showing.
BASELINE_TOLERANCE = 1.15


def _validate(df: pd.DataFrame, factory):
    """Rolling-origin evaluation: fit on data before the validation window, then
    forecast HORIZON days from several origins inside it."""
    n = len(df)
    val_len = int(min(max(HORIZON * 3, n * 0.25), 120))
    train_end = n - val_len
    model = factory().fit(df.iloc[:train_end])
    origins = list(range(train_end, n - HORIZON + 1, 5))
    hists = [df.iloc[:o] for o in origins]
    if hasattr(model, "forecast_many"):
        preds = model.forecast_many(hists, HORIZON)
    else:
        preds = [model.forecast(h, HORIZON) for h in hists]
    errs = []  # (horizon, pct_error)
    for origin, pred in zip(origins, preds):
        actual = df["price"].iloc[origin : origin + HORIZON].to_numpy()
        for h, (a, p) in enumerate(zip(actual, pred)):
            errs.append((h, (p - a) / a))
    if not errs:
        return None
    e = np.array(errs)
    return {
        "mape": float(np.mean(np.abs(e[:, 1])) * 100),
        "mape_7d": float(np.mean(np.abs(e[e[:, 0] < 7, 1])) * 100),
        "errors": e,
    }


def run_forecast(crop, mandi) -> ForecastRun:
    df = load_series(crop, mandi)
    today = timezone.localdate()
    min_points = settings.FORECAST_MIN_POINTS

    def finish(status, message, n=0, last=None, **kw):
        return ForecastRun.objects.create(
            crop=crop, mandi=mandi, status=status, message=message, n_points=n, last_data_date=last or today, **kw
        )

    if df.empty:
        return finish("insufficient", "No price history for this crop at this mandi yet.")
    last = df.index[-1].date()
    n_reported = int(df["reported"].sum())
    if n_reported < min_points:
        return finish(
            "insufficient",
            f"Only {n_reported} reported days of continuous data (need at least {min_points}).",
            n=n_reported, last=last,
        )
    if (today - last).days > STALE_DAYS:
        return finish("insufficient", f"No price reported since {last:%d %b %Y}.", n=n_reported, last=last)

    use_arrivals = df["arrivals"].notna().mean() > 0.8
    results = {}
    for factory in _candidates(use_arrivals):
        try:
            name = factory().kind
            v = _validate(df, factory)
            if v:
                results[name] = (factory, v)
        except Exception as exc:  # one failing model shouldn't kill the run
            log.warning("Model failed for %s/%s: %s", crop, mandi, exc)

    if not results:
        return finish("insufficient", "Not enough data to validate a model.", n=n_reported, last=last)

    baseline = _validate(df, NaiveModel)
    metrics = {k: {"mape": round(v["mape"], 2), "mape_7d": round(v["mape_7d"], 2)} for k, (_, v) in results.items()}
    if baseline:
        metrics["naive_baseline"] = {"mape": round(baseline["mape"], 2), "mape_7d": round(baseline["mape_7d"], 2)}
    best_name = min(results, key=lambda k: results[k][1]["mape"])
    factory, best = results[best_name]
    if best["mape"] > settings.FORECAST_MAX_MAPE:
        return finish(
            "low_accuracy",
            f"Model error ({best['mape']:.1f}%) is above the {settings.FORECAST_MAX_MAPE:.0f}% limit; prices here are too volatile to forecast reliably.",
            n=n_reported, last=last, model_name=best_name, mape=best["mape"], metrics=metrics,
        )
    if baseline and best["mape"] > baseline["mape"] * BASELINE_TOLERANCE:
        return finish(
            "low_accuracy",
            f"No model beat the simple 'last price' baseline ({baseline['mape']:.1f}% error); "
            "recent prices are the best guide here.",
            n=n_reported, last=last, model_name=best_name, mape=best["mape"], metrics=metrics,
        )

    model = factory().fit(df)
    preds = model.forecast(df, HORIZON)
    errs = best["errors"]
    run = finish(
        "ok", "", n=n_reported, last=last, model_name=best_name, mape=round(best["mape"], 2), metrics=metrics
    )
    objs = []
    for h, p in enumerate(preds):
        e = errs[errs[:, 0] <= h, 1]  # pool errors up to this horizon
        lo_q, hi_q = (np.percentile(e, 10), np.percentile(e, 90)) if len(e) >= 5 else (-0.1, 0.1)
        # error = (pred - actual)/actual  =>  actual = pred / (1 + error)
        lower, upper = p / (1 + hi_q), p / (1 + lo_q)
        objs.append(
            Prediction(
                run=run, crop=crop, mandi=mandi,
                prediction_date=last + timedelta(days=h + 1),
                predicted_price=round(p, 2), lower=round(min(lower, p), 2), upper=round(max(upper, p), 2),
            )
        )
    Prediction.objects.bulk_create(objs)
    return run


def get_forecast(crop, mandi, refresh=False) -> ForecastRun:
    """Return a cached run if it is from today and covers the latest data."""
    latest = DailyPrice.objects.filter(crop=crop, mandi=mandi).order_by("-date").values_list("date", flat=True).first()
    run = ForecastRun.objects.filter(crop=crop, mandi=mandi).first()
    if (
        not refresh and run and latest and run.last_data_date >= latest
        and run.created_at >= timezone.now() - timedelta(hours=24)
    ):
        return run
    return run_forecast(crop, mandi)
