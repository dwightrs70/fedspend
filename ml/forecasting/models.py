"""Forecasting models. Each has `name` and `forecast(train, horizon) -> np.ndarray`.

`train` is a monthly pd.Series (month-start index, $ millions). Series can be negative in some
months, so models that need a transform use asinh(x / scale), which behaves like a log for large
values and handles zero and negative values.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.tsa.holtwinters import ExponentialSmoothing


def fiscal_month(calendar_month: int) -> int:
    """Federal fiscal month: October = 1 ... September = 12."""
    return ((calendar_month + 2) % 12) + 1


class SeasonalNaive:
    """Forecast each month with the same month of the previous year (the benchmark)."""

    name = "seasonal_naive"

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        last_year = train.to_numpy(dtype=float)[-12:]
        return np.array([last_year[h % 12] for h in range(horizon)])


class SeasonalShare:
    """Last 12 months' total, spread by the average monthly shares of recent years."""

    def __init__(self, years: int = 3) -> None:
        self.years = years
        self.name = f"seasonal_share_{years}y"

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        values = train.to_numpy(dtype=float)
        n_blocks = min(self.years, len(values) // 12)
        shares = []
        for k in range(1, n_blocks + 1):
            block = values[len(values) - 12 * k : len(values) - 12 * (k - 1)]
            total = block.sum()
            if total > 0:
                shares.append(block / total)
        if not shares:
            return SeasonalNaive().forecast(train, horizon)
        profile = np.mean(shares, axis=0)
        level = values[-12:].sum()
        return np.array([level * profile[h % 12] for h in range(horizon)])


class ETS:
    """Damped-trend, additive-seasonal Holt-Winters on an asinh-transformed series."""

    name = "ets_damped_asinh"

    def __init__(self) -> None:
        self.fallbacks = 0

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        values = train.to_numpy(dtype=float)
        scale = max(float(np.median(np.abs(values))), 1e-9)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = ExponentialSmoothing(
                    np.arcsinh(values / scale),
                    trend="add",
                    damped_trend=True,
                    seasonal="add",
                    seasonal_periods=12,
                    initialization_method="estimated",
                ).fit()
                result = np.sinh(np.asarray(fit.forecast(horizon))) * scale
            if not np.all(np.isfinite(result)):
                raise ValueError("non-finite forecast")
            return result
        except Exception:
            self.fallbacks += 1
            return SeasonalNaive().forecast(train, horizon)


class GradientBoosting:
    """Direct multi-horizon gradient boosting on calendar and lag features (one model per fit)."""

    name = "hist_gbm_direct"
    MIN_ORIGIN = 23  # need two years of history for the trailing-year comparison

    def __init__(self, seed: int = 0) -> None:
        self.seed = seed

    @staticmethod
    def _features(z: np.ndarray, index: pd.DatetimeIndex, origin: int, h: int) -> list[float]:
        target = origin + h
        target_month = (index[origin].month - 1 + h) % 12 + 1
        lag12 = z[target - 12] if 0 <= target - 12 <= origin else np.nan
        lag24 = z[target - 24] if 0 <= target - 24 <= origin else np.nan
        trailing12 = z[origin - 11 : origin + 1].mean()
        previous12 = z[origin - 23 : origin - 11].mean() if origin >= 23 else np.nan
        return [
            h,
            fiscal_month(target_month),
            lag12,
            lag24,
            trailing12,
            z[origin - 2 : origin + 1].mean(),
            trailing12 - previous12,
        ]

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        values = train.to_numpy(dtype=float)
        scale = max(float(np.median(np.abs(values))), 1e-9)
        z = np.arcsinh(values / scale)
        n = len(z)
        features, targets = [], []
        for origin in range(self.MIN_ORIGIN, n - 1):
            for h in range(1, 13):
                if origin + h > n - 1:
                    break
                features.append(self._features(z, train.index, origin, h))
                targets.append(z[origin + h])
        if len(targets) < 30:
            return SeasonalNaive().forecast(train, horizon)
        model = HistGradientBoostingRegressor(
            max_depth=3,
            learning_rate=0.05,
            max_iter=200,
            min_samples_leaf=10,
            early_stopping=False,
            random_state=self.seed,
        )
        model.fit(np.array(features), np.array(targets))
        rows = [self._features(z, train.index, n - 1, h) for h in range(1, horizon + 1)]
        return np.sinh(model.predict(np.array(rows))) * scale


class ETSSmeared:
    """EXPLORATORY. ETS on the asinh scale with a smearing correction to restore the mean.

    Back-transforming a forecast from a transformed scale gives roughly the median, which is
    below the mean for right-skewed series. Smearing averages sinh(forecast + e) over the model's
    in-sample residuals e (Duan's smearing estimator, adapted to asinh).
    """

    name = "ets_damped_asinh_smeared"

    def __init__(self) -> None:
        self.fallbacks = 0

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        values = train.to_numpy(dtype=float)
        scale = max(float(np.median(np.abs(values))), 1e-9)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = ExponentialSmoothing(
                    np.arcsinh(values / scale),
                    trend="add",
                    damped_trend=True,
                    seasonal="add",
                    seasonal_periods=12,
                    initialization_method="estimated",
                ).fit()
                point = np.asarray(fit.forecast(horizon))
                residuals = np.asarray(fit.resid, dtype=float)
                residuals = residuals[np.isfinite(residuals)]
                result = np.sinh(point[:, None] + residuals[None, :]).mean(axis=1) * scale
            if not np.all(np.isfinite(result)):
                raise ValueError("non-finite forecast")
            return result
        except Exception:
            self.fallbacks += 1
            return SeasonalNaive().forecast(train, horizon)


class ETSRaw:
    """EXPLORATORY. Damped-trend additive-seasonal Holt-Winters on the raw dollar scale.

    No transform, so the forecast is a mean by construction; it can go negative and ignores that
    seasonal swings grow with the level.
    """

    name = "ets_damped_raw"

    def __init__(self) -> None:
        self.fallbacks = 0

    def forecast(self, train: pd.Series, horizon: int) -> np.ndarray:
        values = train.to_numpy(dtype=float)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                fit = ExponentialSmoothing(
                    values,
                    trend="add",
                    damped_trend=True,
                    seasonal="add",
                    seasonal_periods=12,
                    initialization_method="estimated",
                ).fit()
                result = np.asarray(fit.forecast(horizon), dtype=float)
            if not np.all(np.isfinite(result)):
                raise ValueError("non-finite forecast")
            return result
        except Exception:
            self.fallbacks += 1
            return SeasonalNaive().forecast(train, horizon)


def default_models() -> list:
    """The frozen model set. Do not change these after looking at test-fold results."""
    return [SeasonalNaive(), SeasonalShare(3), ETS(), GradientBoosting()]


def exploratory_models() -> list:
    """Variants added after seeing the first results; reported separately and labelled as such."""
    return [ETSSmeared(), ETSRaw()]
