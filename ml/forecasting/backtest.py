"""Rolling-origin backtesting: no look-ahead, 12-month horizon, one fold per fiscal year."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ml.forecasting import metrics


@dataclass
class Fold:
    fiscal_year: int
    origin: pd.Timestamp  # first forecast month (October)
    train: pd.Series
    test: pd.Series


def make_folds(
    series: pd.Series, first_test_fy: int = 2022, last_test_fy: int = 2026, horizon: int = 12
) -> list[Fold]:
    """One fold per fiscal year: train on everything before October, test on the next 12 months."""
    folds = []
    for fiscal_year in range(first_test_fy, last_test_fy + 1):
        origin = pd.Timestamp(year=fiscal_year - 1, month=10, day=1)
        train = series[series.index < origin]
        test = series[
            (series.index >= origin) & (series.index < origin + pd.DateOffset(months=horizon))
        ]
        if len(test) == horizon and len(train) >= 36:
            folds.append(Fold(fiscal_year, origin, train, test))
    return folds


def run_backtest(series: pd.Series, models: list, folds: list[Fold], horizon: int = 12):
    """Return (predictions, fold_metrics) as DataFrames."""
    prediction_rows, metric_rows = [], []
    for model in models:
        for fold in folds:
            forecast = np.asarray(model.forecast(fold.train, horizon), dtype=float)
            actual = fold.test.to_numpy(dtype=float)
            for month, y_true, y_pred in zip(fold.test.index, actual, forecast, strict=True):
                prediction_rows.append(
                    {
                        "model": model.name,
                        "fiscal_year": fold.fiscal_year,
                        "month_start": month,
                        "actual": y_true,
                        "forecast": y_pred,
                    }
                )
            train_values = fold.train.to_numpy(dtype=float)
            metric_rows.append(
                {
                    "model": model.name,
                    "fiscal_year": fold.fiscal_year,
                    "mae": metrics.mae(actual, forecast),
                    "mase": metrics.mase(actual, forecast, train_values),
                    "wape": metrics.wape(actual, forecast),
                    "annual_pct_error": metrics.annual_pct_error(actual, forecast),
                }
            )
    return pd.DataFrame(prediction_rows), pd.DataFrame(metric_rows)


def summarize(fold_metrics: pd.DataFrame, benchmark: str = "seasonal_naive") -> pd.DataFrame:
    """Average the fold metrics per model and add the error relative to the benchmark."""
    base = fold_metrics[fold_metrics["model"] == benchmark].set_index("fiscal_year")["mae"]
    rows = []
    for model, group in fold_metrics.groupby("model", sort=False):
        ratios = (
            group.set_index("fiscal_year")["mae"] / base.reindex(group["fiscal_year"]).to_numpy()
        )
        ratios = ratios.replace([np.inf, -np.inf], np.nan).dropna()
        relative = float(np.exp(np.log(ratios).mean())) if len(ratios) else np.nan
        rows.append(
            {
                "model": model,
                "folds": len(group),
                "mean_mase": group["mase"].mean(),
                "mean_wape": group["wape"].mean(),
                "mean_abs_annual_pct_error": group["annual_pct_error"].abs().mean(),
                "rel_mae_vs_benchmark": relative,
            }
        )
    return pd.DataFrame(rows)
