# dbt project (dbt Core 1.12 + dbt-duckdb)

Transforms the raw Parquet layer (`data/raw_parquet`, written by `ingestion.convert_to_parquet`)
into typed, tested models inside a local DuckDB file (`data/fedspend.duckdb`, gitignored).

```bash
make dbt-build     # run all models and tests
make dbt-docs      # generate and serve the docs site
```

## Layers

| Layer | Models | Purpose |
|---|---|---|
| staging (views) | `stg_assistance_transactions`, `stg_contracts_transactions`, `stg_archive_files` | Type the raw text columns; one row per transaction per archive file and snapshot. |
| intermediate (tables) | `int_assistance_current`, `int_contracts_current` | Current state: latest Full per fiscal year; provisional Delta rows for years with no Full. Rule documented in `macros/current_state.sql` and `docs/source-data-notes.md`. |
| ops (tables) | `snapshot_row_churn` | Rows added/removed between consecutive snapshots of each archive file. |
| marts (tables) | `fct_transactions`, `fct_award_snapshots`, `dim_award`, `dim_recipient` (Type 2), `dim_agency`, `dim_date`, `mart_monthly_obligations` | Star schema plus the monthly forecasting input; see [docs/data-model.md](/docs/data-model.md). |

## Tests worth knowing

- `assert_expected_full_files_in_latest_snapshot` fails if the latest snapshot lacks any Full file
  we expect (agencies x award types x fiscal years; configured under `vars` in `dbt_project.yml`).
- `assert_full_file_removals_within_threshold` warns if a Full file loses more than 1% of its rows
  between snapshots.
- `unique` on `transaction_key` in both `int_*_current` models checks the current-state rule.

## Assumptions

- At least one Delta file has been converted: Delta files supply the `correction_delete_ind`
  column that staging selects.
- Only the commonly used columns are typed in staging; the rest stay in the raw layer.
- `raw_parquet_dir` is relative to this folder, so run dbt from here (the Makefile does).

## Results

Forecasting monthly obligations. Seasonal models beat a seasonal-naive benchmark by about 17–20% on monthly error for the two contracts series; gradient boosting did not earn its complexity at 60–100 points per fold. DHS assistance is not reliably forecastable, and Treasury assistance is deliberately not forecast (one-time pandemic programs). DHS contracts' large errors in FY2025–26 come mostly from a few very large awards: transactions of $250M or more are 91% of the FY2025 increase and 77% of the FY2026 increase. All model definitions are frozen, so FY2027 is a true holdout. Details and caveats: [docs/forecasting.md](/docs/forecasting.md).
