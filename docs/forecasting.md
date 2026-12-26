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

Outputs: `data/forecast_backtest/<measure>/` (summary, per-fold metrics, predictions) and the MLflow
experiment `fedspend-monthly-forecast`.

## Known limitations

- Spending shocks (new appropriations, disasters) are not forecastable from history.
- Series are net of de-obligations; negative months occur in the assistance series.
- Only the latest snapshot's version of each month is used, and recent months can still be revised.

## Follow-up experiments (defined after the first results)

Both follow from the first run, so they are exploratory. The four frozen models and the
evaluation protocol above are unchanged, and results for them are not re-tuned.

**Large-transaction ablation.** The monthly mart splits out transactions whose absolute amount is
at or above a fixed threshold of $250 million (dbt var `large_transaction_threshold_usd`, chosen
before running the experiment). `--measure net_obligations_excl_large` reruns the same models and
folds on the series without them. If the FY2026 DHS contracts error falls to the level of earlier
folds, the shock came from a handful of mega-awards; if it stays high, the shift is broad. Caveats:
removing transactions changes the target, so absolute errors are not comparable with the main
table, only the pattern across folds is; a fixed nominal threshold lets more transactions
qualify as budgets grow; and large transactions may themselves be partly predictable (recurring
awards), which this does not explore.

**Exploratory ETS variants** (`--include-exploratory`, tagged `model_set=exploratory` in MLflow):
- `ets_damped_asinh_smeared`: the frozen ETS with a smearing correction, to test whether its
  annual-total bias on DHS assistance comes from back-transforming to a median-like forecast.
- `ets_damped_raw`: the same ETS on the raw dollar scale (a mean by construction, but it can go
  negative and ignores level-dependent seasonality).

Decision rule stated in advance: the back-transform explanation is supported only if the smeared
variant reduces the annual-total error on DHS assistance in the FY2025 and FY2026 folds without a
clearly worse monthly error. Otherwise it is not.

FY2027 remains the true holdout for every model, frozen or exploratory.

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

### Large-transaction ablation (threshold $250 million, fixed in advance)

Same frozen models and folds on the series with transactions at or above $250 million removed.

| Series | Model | Mean MASE | Mean WAPE | Mean abs. annual error | rel_mae |
|---|---|---|---|---|---|
| 020_contracts | seasonal_naive | 1.131 | 0.261 | 0.104 | 1.000 |
| 020_contracts | seasonal_share_3y | 0.902 | 0.206 | 0.104 | 0.797 |
| 020_contracts | ets_damped_asinh | 0.913 | 0.202 | 0.092 | 0.803 |
| 020_contracts | hist_gbm_direct | 1.324 | 0.302 | 0.135 | 1.178 |
| 070_assistance | seasonal_naive | 1.179 | 0.480 | 0.066 | 1.000 |
| 070_assistance | seasonal_share_3y | 1.225 | 0.490 | 0.066 | 1.152 |
| 070_assistance | ets_damped_asinh | 1.161 | 0.458 | 0.173 | 1.079 |
| 070_assistance | hist_gbm_direct | 1.281 | 0.519 | 0.104 | 1.190 |
| 070_contracts | seasonal_naive | 1.657 | 0.274 | 0.099 | 1.000 |
| 070_contracts | seasonal_share_3y | 1.415 | 0.232 | 0.099 | 0.812 |
| 070_contracts | ets_damped_asinh | 1.266 | 0.209 | 0.050 | 0.746 |
| 070_contracts | hist_gbm_direct | 1.614 | 0.272 | 0.095 | 0.989 |

DHS contracts, net obligations by fiscal year ($ millions; "large" is at or above $250 million):

| Fiscal year | Net | Core (no large) | Large | Large transactions | Large as % of net |
|---|---|---|---|---|---|
| 2017 | 16,302 | 15,527 | 775 | 2 | 4.8 |
| 2018 | 18,224 | 17,612 | 612 | 2 | 3.4 |
| 2019 | 17,643 | 16,414 | 1,228 | 2 | 7.0 |
| 2020 | 19,658 | 18,218 | 1,440 | 4 | 7.3 |
| 2021 | 19,807 | 19,449 | 358 | 1 | 1.8 |
| 2022 | 21,175 | 20,895 | 279 | 1 | 1.3 |
| 2023 | 24,014 | 23,189 | 825 | 3 | 3.4 |
| 2024 | 23,677 | 23,362 | 315 | 3 | 1.3 |
| 2025 | 28,447 | 23,772 | 4,675 | 11 | 16.4 |
| 2026 | 73,385 | 34,149 | 39,237 | 53 | 53.5 |

- **Large transactions explain most of DHS contracts' recent jumps.** They are 91% of the FY2025
  increase ($4.4B of $4.8B; the core series was flat) and 77% of the FY2026 increase ($34.6B of
  $44.9B). The core series still rose 44% in FY2026, so the shift is not only a few mega-awards.
- **Effect on the benchmark:** the seasonal-naive error on the 12-month total improves from -17%
  to -2% in FY2025 and from -61% to -30% in FY2026 (computed from the totals above, where the
  benchmark's annual total equals the previous fiscal year's total).
- **DHS contracts, models:** on the core series the benchmark's mean MASE falls from 2.78 to 1.66
  and its annual-total error roughly halves (0.195 to 0.099). ETS remains the best model (relative
  MAE 0.746). Per fold, core-series MASE in FY2026 is 2.36 (ETS), 2.49 (gradient boosting), 2.79
  (seasonal share) and 3.12 (benchmark), against 7.7 to 8.7 on the full series and 0.6 to 1.4 in
  FY2022 to FY2024. Large transactions therefore explain most of the jump, but a broad increase
  remains. In FY2025 the core total was flat (benchmark total error -2%) yet core MASE is 1.7 to
  2.4, so the monthly timing changed while the annual amount did not. Annual-total error in
  FY2026: -61% to -70% on the full series for every model; on the core series -30% (benchmark),
  -16% (ETS) and -24% (gradient boosting).
- **DHS assistance:** on the core series no model beats the benchmark (relative MAE 1.08 to 1.19).
  The ETS advantage seen on the full series (0.899) depended on the large transactions. Large
  transactions are 10% to 60% of a year's net obligations here (FY2020: $43.7B in 47
  transactions), while the core stays at $29B to $34B from FY2020 to FY2025 and is $28.0B in
  FY2026. Per fold on the core series, ETS beats the benchmark by MASE in FY2022 and FY2026 only,
  and its low bias persists (annual-total error -14% in FY2025 and -41% in FY2026, against at most
  +/-19% for the benchmark), so the bias is not only a large-transaction effect.
- **Treasury assistance:** large transactions are 83% of FY2020 ($146.5B of $176.6B; 134
  transactions) and 65% of FY2021 ($285.8B of $440.6B; 234 transactions). With them removed the
  core series is still $30.2B and $154.8B, against $0.4B to $0.6B in normal years: the
  pandemic-era regime is broad, which supports excluding the series from modelling.
- **Treasury contracts:** unchanged by the ablation (two large transactions in total, $2.4M, in FY2025).

### Exploratory ETS variants (defined after the first results)

| Series | Model | Mean MASE | Mean WAPE | Mean abs. annual error | rel_mae |
|---|---|---|---|---|---|
| 020_contracts | ets_damped_asinh_smeared | 1.018 | 0.226 | 0.110 | 0.843 |
| 020_contracts | ets_damped_raw | 1.081 | 0.239 | 0.146 | 0.900 |
| 070_assistance | ets_damped_asinh_smeared | 0.660 | 0.572 | 0.200 | 0.938 |
| 070_assistance | ets_damped_raw | 0.881 | 0.771 | 0.302 | 1.287 |
| 070_contracts | ets_damped_asinh_smeared | 2.537 | 0.298 | 0.182 | 0.794 |
| 070_contracts | ets_damped_raw | 2.623 | 0.312 | 0.179 | 0.847 |

- **The pre-stated rule is met, but the effect is small.** The rule required the smeared variant to
  reduce the annual-total error on DHS assistance in the FY2025 and FY2026 folds without clearly
  worse monthly error. Annual-total error improves from -28% to -18% (FY2025) and from -43% to
  -35% (FY2026), with essentially unchanged monthly MASE (1.10 to 1.11 and 0.78 to 0.77). Smearing
  raises totals by 8 to 18 points in every fold, which helps when ETS under-forecasts (FY2024 to
  FY2026) and hurts when it over-forecasts (FY2022: -2% to +15%; FY2023: +12% to +30%), so the mean
  absolute annual error is unchanged (0.200 for both). The back-transform effect is real but
  explains only a minority of the bias (10 of 28 points in FY2025, 8 of 43 in FY2026).
  An earlier version of this document judged the rule from the averages and called it unsupported;
  that was a misreading of a rule defined on two folds.
- **The raw-scale ETS**, a mean forecast by construction, is worse: annual-total error -40%, -14%,
  -31%, -40%, +26% for FY2022 to FY2026, and it is worse than the benchmark (relative MAE 1.287).
- **Open question:** most of ETS's low bias on DHS assistance remains after smearing and also
  appears on the core series. It may come from the damped trend extrapolating a lumpy history. This
  is untested; no further variants were added, to avoid searching the same five folds for a
  pattern. FY2027 is the test.

### Limits of this evidence

- Five folds per series, with overlapping training sets: differences of 10% to 20% in relative
  error are suggestive, not statistically established.
- The FY2026 fold carries a shock no model could anticipate.
- Anything analysed after seeing these results (the excluding-FY2026 averages, the ETS bias
  explanation) is exploratory. The model definitions are frozen as of this run so that FY2027,
  once the year closes and complete months are available, serves as a true holdout.
