# Forecasting monthly obligations

Forecasts monthly net obligations (dollars, in millions) for three agency x award-type series,
12 months ahead, and measures how much better a model does than the simplest reasonable
benchmark. Results are added to this file after each run.

## Series and what is deliberately excluded

| Series | Treatment | Why |
|---|---|---|
| `070_contracts` (DHS) | Modelled | Seasonal with growth. FY2026 contains a level shift (about 2.6x), concentrated in a few very large Customs and Border Protection and Coast Guard awards, which no model could predict from history. |
| `020_contracts` (Treasury) | Modelled | The smoothest series (coefficient of variation 0.47, no negative months). |
| `070_assistance` (DHS) | Modelled, expected to be hard | Lumpy and disaster-driven (coefficient of variation 1.4, two negative months). |
| `020_assistance` (Treasury) | **Not modelled** | Dominated by one-time pandemic-era programs: $177B in FY2020 and $441B in FY2021 versus $0.3 to 2.8B in FY2023 to FY2026, with 28 negative months of 120. A model trained across that break would learn the break. |

Training and evaluation use complete months only: months that are not provisional (FY2027 comes
from a Delta file with no Full file yet) and at least 3 months before the snapshot (late
reporting makes the newest months incomplete). That leaves FY2017 to FY2026, 120 months.

## Evaluation protocol

- **Rolling origin, no look-ahead.** One fold per fiscal year, FY2022 to FY2026. For each fold the
  model is trained on every month before October of that year and forecasts the next 12 months.
- **Benchmark:** seasonal naive (each month equals the same month a year earlier).
- **Metrics:** MASE (scaled by the benchmark's in-sample error; undefined when a series repeats
  exactly), WAPE, the signed error of the 12-month total, and `rel_mae_vs_benchmark`, the geometric
  mean over folds of the model's MAE divided by the benchmark's MAE. Below 1 beats the benchmark.
- The FY2026 fold includes the DHS contracts level shift, so every model should do badly there.
  That is reported, not hidden.

## Models

1. **Seasonal naive** (benchmark).
2. **Seasonal share:** last 12 months' total spread by the average monthly shares of the last 3 years.
3. **ETS:** damped-trend, additive-seasonal Holt-Winters on an asinh-transformed series (asinh
   handles zero and negative months). Falls back to seasonal naive, and counts the fallbacks, if a
   fit fails.
4. **Gradient boosting:** direct multi-horizon `HistGradientBoostingRegressor` on fiscal month,
   horizon, same-month lags (12 and 24 months), trailing 3- and 12-month means and the year-over-year
   change.

With 120 points per series, simple models are expected to be hard to beat. A model that does not
beat the benchmark is reported as such.

## Running it

```bash
make forecast                                   # all modelled series, logs to MLflow
python -m ml.forecasting.run_backtest --series 070_contracts --no-mlflow
mlflow ui --backend-store-uri sqlite:///data/mlflow.db
```

Outputs: `data/forecast_backtest/` (summary, per-fold metrics, predictions) and the MLflow
experiment `fedspend-monthly-forecast`.

## Known limitations

- Spending shocks (new appropriations, disasters) are not forecastable from history.
- Series are net of de-obligations; negative months occur in the assistance series.
- Only the latest snapshot's version of each month is used, and recent months can still be revised.

## Results

_To be added after the first run on the real series._
