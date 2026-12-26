"""Run the backtest for the monthly obligation series and log the results to MLflow.

Usage (from the repo root, after `make dbt-build`):
    python -m ml.forecasting.run_backtest
    python -m ml.forecasting.run_backtest --series 070_contracts --no-mlflow
    python -m ml.forecasting.run_backtest --measure net_obligations_excl_large   # ablation
    python -m ml.forecasting.run_backtest --include-exploratory                  # extra variants

Treasury assistance (020_assistance) is excluded by default: its history is dominated by
one-time pandemic-era programs, so no model trained on it can be trusted (see docs).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from ml.forecasting.backtest import make_folds, run_backtest, summarize
from ml.forecasting.data import DEFAULT_DB, MEASURES, load_series
from ml.forecasting.models import default_models, exploratory_models

DEFAULT_EXCLUDED = {"020_assistance"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--series", nargs="+", help="Series names, e.g. 070_contracts")
    parser.add_argument("--first-test-fy", type=int, default=2022)
    parser.add_argument("--last-test-fy", type=int, default=2026)
    parser.add_argument("--tracking-uri", default="sqlite:///data/mlflow.db")
    parser.add_argument("--experiment", default="fedspend-monthly-forecast")
    parser.add_argument("--out-dir", type=Path, default=Path("data/forecast_backtest"))
    parser.add_argument(
        "--measure",
        choices=MEASURES,
        default="net_obligations",
        help="net_obligations_excl_large drops transactions above the mart's large threshold",
    )
    parser.add_argument(
        "--include-exploratory",
        action="store_true",
        help="also run variants added after seeing the first results (labelled exploratory)",
    )
    parser.add_argument("--no-mlflow", action="store_true")
    args = parser.parse_args()

    all_series = load_series(args.db, measure=args.measure)
    names = args.series or sorted(set(all_series) - DEFAULT_EXCLUDED)
    out_dir = args.out_dir / args.measure
    out_dir.mkdir(parents=True, exist_ok=True)

    mlflow = None
    if not args.no_mlflow:
        import mlflow as mlflow_module

        mlflow = mlflow_module
        mlflow.set_tracking_uri(args.tracking_uri)
        mlflow.set_experiment(args.experiment)

    summaries = []
    for name in names:
        series = all_series[name]
        folds = make_folds(series, args.first_test_fy, args.last_test_fy)
        models = default_models()
        frozen_names = {m.name for m in models}
        if args.include_exploratory:
            models += exploratory_models()
        predictions, fold_metrics = run_backtest(series, models, folds)
        summary = summarize(fold_metrics)
        summary.insert(0, "series", name)
        summaries.append(summary)
        predictions.to_csv(out_dir / f"predictions_{name}.csv", index=False)
        fold_metrics.to_csv(out_dir / f"fold_metrics_{name}.csv", index=False)

        if mlflow is not None:
            fallbacks = {m.name: getattr(m, "fallbacks", 0) for m in models}
            for row in summary.to_dict("records"):
                model_name = row["model"]
                suffix = "" if args.measure == "net_obligations" else f"-{args.measure}"
                with mlflow.start_run(run_name=f"{name}-{model_name}{suffix}"):
                    mlflow.set_tag(
                        "model_set", "frozen" if model_name in frozen_names else "exploratory"
                    )
                    mlflow.log_params(
                        {
                            "series": name,
                            "model": model_name,
                            "measure": args.measure,
                            "horizon_months": 12,
                            "test_fiscal_years": f"{args.first_test_fy}-{args.last_test_fy}",
                            "training_months_last_fold": len(folds[-1].train),
                            "fallbacks_to_seasonal_naive": fallbacks.get(model_name, 0),
                        }
                    )
                    mlflow.log_metrics(
                        {
                            "mean_mase": row["mean_mase"],
                            "mean_wape": row["mean_wape"],
                            "mean_abs_annual_pct_error": row["mean_abs_annual_pct_error"],
                            "rel_mae_vs_benchmark": row["rel_mae_vs_benchmark"],
                        }
                    )
                    per_fold = fold_metrics[fold_metrics["model"] == model_name]
                    for fold_row in per_fold.to_dict("records"):
                        mlflow.log_metric(f"mase_fy{fold_row['fiscal_year']}", fold_row["mase"])
                    mlflow.log_artifact(str(out_dir / f"predictions_{name}.csv"))

    result = pd.concat(summaries, ignore_index=True)
    result.to_csv(out_dir / "summary.csv", index=False)
    print(result.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
