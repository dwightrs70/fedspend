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

## Results (first run on the 2026-12-06 snapshot; test fiscal years FY2022 to FY2026)

`rel_mae` is the geometric mean over folds of the model's MAE divided by the seasonal-naive MAE
(below 1.0 beats the benchmark). Models were not tuned on these folds.

| Series | Model | Mean MASE | Mean WAPE | Mean abs. annual error | rel_mae |
|---|---|---|---|---|---|
| 020_contracts | seasonal_naive | 1.175 | 0.273 | 0.104 | 1.000 |
| 020_contracts | seasonal_share_3y | 0.945 | 0.217 | 0.104 | 0.795 |
| 020_contracts | ets_damped_asinh | 0.962 | 0.214 | 0.093 | 0.807 |
| 020_contracts | hist_gbm_direct | 1.367 | 0.313 | 0.128 | 1.169 |
| 070_assistance | seasonal_naive | 0.777 | 0.679 | 0.127 | 1.000 |
| 070_assistance | seasonal_share_3y | 0.745 | 0.653 | 0.127 | 1.048 |
| 070_assistance | ets_damped_asinh | 0.639 | 0.551 | 0.200 | 0.899 |
| 070_assistance | hist_gbm_direct | 0.736 | 0.626 | 0.077 | 0.935 |
| 070_contracts | seasonal_naive | 2.783 | 0.347 | 0.195 | 1.000 |
| 070_contracts | seasonal_share_3y | 2.500 | 0.303 | 0.195 | 0.834 |
| 070_contracts | ets_damped_asinh | 2.562 | 0.302 | 0.196 | 0.811 |
| 070_contracts | hist_gbm_direct | 2.889 | 0.356 | 0.236 | 1.029 |

### Findings

- **Simple models win; gradient boosting does not earn its complexity.** On the two contracts
  series, seasonal share and ETS beat the benchmark by about 17% to 20% on monthly error.
  Gradient boosting is no better than the benchmark on DHS contracts and 17% worse on Treasury
  contracts (60 to 100 training points per fold is too few).
- **DHS contracts: the FY2026 fold dominates.** MASE by test year (values read from the MLflow
  charts, rounded to two decimals):

  | Model | FY2022 | FY2023 | FY2024 | FY2025 | FY2026 |
  |---|---|---|---|---|---|
  | Seasonal naive | 0.77 | 0.94 | 1.19 | 2.85 | 8.17 |
  | Seasonal share | 0.65 | 0.68 | 0.94 | 2.51 | 7.72 |
  | ETS | 0.58 | 0.75 | 0.84 | 2.34 | 8.31 |
  | Gradient boosting | 0.95 | 1.15 | 0.89 | 2.71 | 8.74 |

  FY2026 contains a roughly 2.6x level shift concentrated in a few very large Customs and Border
  Protection and Coast Guard awards (the 10 largest transactions are 23% of the year's net
  obligations), which cannot be predicted from history. Every model scores about 8 there.
  Seasonal share beats the benchmark in all five folds; ETS in four; gradient boosting in two.
  Excluding FY2026 (a description of where the error sits, chosen after seeing the folds), the
  four-fold mean MASE is 1.44 (naive), 1.20 (seasonal share), 1.13 (ETS), 1.43 (gradient boosting).
- **DHS assistance: no model reliably beats the benchmark.** ETS wins two of five folds (FY2022
  and FY2026) and loses three; most of its average advantage comes from FY2026. Gradient boosting
  wins three folds by small margins.
- **Metrics disagree, which is informative.** ETS has the best monthly error on DHS assistance but
  the worst annual-total error (signed error of the 12-month total: -2%, +12%, -15%, -28%, -43%
  for FY2022 to FY2026). A likely cause (not tested) is that back-transforming an asinh-scale
  forecast gives something closer to a median than a mean; monthly absolute error rewards
  median-like forecasts, while totals need the mean.
- **Seasonal naive and seasonal share have identical annual-total errors by construction** (both
  use last year's total as the level and differ only in monthly shape).
- **Treasury contracts:** the benchmark over-forecast the FY2026 total by 21% because spending
  fell; ETS was within 2%.

### Limits of this evidence

- Five folds per series, with overlapping training sets: differences of 10% to 20% in relative
  error are suggestive, not statistically established.
- The FY2026 fold carries a shock no model could anticipate.
- Anything analysed after seeing these results (the excluding-FY2026 averages, the ETS bias
  explanation) is exploratory. The model definitions are frozen as of this run so that FY2027,
  once the year closes and complete months are available, serves as a true holdout.
