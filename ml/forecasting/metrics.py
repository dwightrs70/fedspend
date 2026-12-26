"""Forecast accuracy metrics."""

from __future__ import annotations

import numpy as np


def mae(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.abs(y_true - y_pred)))


def seasonal_scale(y_train: np.ndarray, m: int = 12) -> float:
    """In-sample mean absolute error of the seasonal naive forecast (the MASE denominator)."""
    return float(np.mean(np.abs(y_train[m:] - y_train[:-m])))


def mase(y_true: np.ndarray, y_pred: np.ndarray, y_train: np.ndarray, m: int = 12) -> float:
    """Mean absolute scaled error: below 1 means better than the in-sample seasonal naive."""
    scale = seasonal_scale(y_train, m)
    return float("nan") if scale == 0 else mae(y_true, y_pred) / scale


def wape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Weighted absolute percentage error: total absolute error over total absolute actuals."""
    denominator = float(np.sum(np.abs(y_true)))
    if denominator == 0:
        return float("nan")
    return float(np.sum(np.abs(y_true - y_pred))) / denominator


def annual_pct_error(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Signed error of the forecast total versus the actual total over the horizon."""
    actual = float(np.sum(y_true))
    return float("nan") if actual == 0 else (float(np.sum(y_pred)) - actual) / abs(actual)
