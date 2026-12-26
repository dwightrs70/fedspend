import sys

import duckdb
import numpy as np
import pandas as pd
import pytest

from ml.forecasting import metrics
from ml.forecasting.backtest import make_folds, run_backtest, summarize
from ml.forecasting.data import load_series
from ml.forecasting.models import (
    ETS,
    ETSRaw,
    ETSSmeared,
    GradientBoosting,
    SeasonalNaive,
    SeasonalShare,
    default_models,
    exploratory_models,
)
from ml.forecasting.run_backtest import main


def seasonal_series(years: int = 8, start: str = "2016-10-01", trend: float = 0.0) -> pd.Series:
    pattern = np.array([4, 4, 6, 5, 6, 8, 8, 9, 7, 8, 10, 25], dtype=float)  # Oct..Sep
    values = np.concatenate([pattern * (1 + trend * y) for y in range(years)])
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq="MS"))


def test_seasonal_naive_repeats_last_year():
    s = seasonal_series()
    forecast = SeasonalNaive().forecast(s, 12)
    assert np.allclose(forecast, s.to_numpy()[-12:])


def test_seasonal_share_recovers_a_stable_pattern():
    s = seasonal_series()
    assert np.allclose(SeasonalShare(3).forecast(s, 12), s.to_numpy()[-12:])


def test_models_return_finite_forecasts_of_the_right_length():
    s = seasonal_series(years=7, trend=0.05)
    for model in (SeasonalNaive(), SeasonalShare(2), ETS(), GradientBoosting()):
        out = model.forecast(s, 12)
        assert out.shape == (12,) and np.all(np.isfinite(out)), model.name


def test_models_handle_negative_months():
    s = seasonal_series(years=6)
    s.iloc[10] = -3.0
    for model in (ETS(), GradientBoosting()):
        assert np.all(np.isfinite(model.forecast(s, 12)))


def test_ets_falls_back_instead_of_crashing_on_tiny_history():
    model = ETS()
    out = model.forecast(seasonal_series(years=1), 12)
    assert out.shape == (12,) and model.fallbacks == 1


def test_metrics_known_values():
    y_true, y_pred = np.array([10.0, 20.0]), np.array([12.0, 18.0])
    assert metrics.mae(y_true, y_pred) == 2.0
    assert abs(metrics.wape(y_true, y_pred) - 4 / 30) < 1e-12
    assert abs(metrics.annual_pct_error(y_true, y_pred) - 0.0) < 1e-12
    train = np.arange(24, dtype=float)  # seasonal differences are all 12
    assert metrics.seasonal_scale(train) == 12.0
    assert metrics.mase(y_true, y_pred, train) == 2.0 / 12.0


def test_folds_have_no_lookahead_and_a_full_horizon():
    s = seasonal_series(years=11)  # Oct 2016 .. Sep 2027
    folds = make_folds(s, first_test_fy=2022, last_test_fy=2026)
    assert [f.fiscal_year for f in folds] == [2022, 2023, 2024, 2025, 2026]
    for fold in folds:
        assert fold.train.index.max() < fold.origin <= fold.test.index.min()
        assert len(fold.test) == 12 and fold.test.index.min() == fold.origin


def test_mase_is_undefined_when_the_training_series_repeats_exactly():
    train = seasonal_series(years=4).to_numpy()
    assert np.isnan(metrics.mase(np.ones(12), np.ones(12), train))


def test_perfect_seasonal_series_is_forecast_exactly():
    s = seasonal_series(years=11)
    folds = make_folds(s)
    predictions, fold_metrics = run_backtest(s, [SeasonalNaive(), SeasonalShare(3)], folds)
    summary = summarize(fold_metrics)
    assert set(summary["model"]) == {"seasonal_naive", "seasonal_share_3y"}
    assert len(predictions) == 2 * 5 * 12
    assert (summary["mean_wape"] < 1e-9).all()


def test_load_series_keeps_only_complete_months(tmp_path):
    db = tmp_path / "t.duckdb"
    con = duckdb.connect(str(db))
    con.execute(
        """create table mart_monthly_obligations as
           select d::date as month_start, '070' as agency_code, 'contracts' as award_type,
                  1000000.0 as net_obligations,
                  400000.0 as net_obligations_excl_large,
                  d >= date '2026-10-01' as is_provisional,
                  date_diff('month', d::date, date '2026-12-01') as months_before_snapshot
           from generate_series(date '2016-10-01', date '2026-12-01', interval 1 month) t(d)"""
    )
    con.close()
    series = load_series(db, min_months_before_snapshot=3)
    s = series["070_contracts"]
    assert s.index.max() == pd.Timestamp("2026-09-01")  # Oct and Nov are provisional
    assert s.iloc[0] == 1.0  # converted to $ millions


def test_load_series_can_select_the_core_measure_and_rejects_unknown_ones(tmp_path):
    db = make_mart_db(tmp_path)
    core = load_series(db, measure="net_obligations_excl_large")["070_contracts"]
    full = load_series(db)["070_contracts"]
    assert (core < full).all()
    with pytest.raises(ValueError):
        load_series(db, measure="net_obligations; drop table mart_monthly_obligations")


def lumpy_positive_series(years: int = 8) -> pd.Series:
    rng = np.random.default_rng(3)
    base = seasonal_series(years=years).to_numpy()
    values = base * 100 * rng.lognormal(0, 0.8, len(base))
    return pd.Series(values, index=pd.date_range("2016-10-01", periods=len(values), freq="MS"))


def test_smearing_raises_the_forecast_total_for_a_skewed_positive_series():
    train = lumpy_positive_series()
    plain = ETS().forecast(train, 12).sum()
    smeared = ETSSmeared().forecast(train, 12).sum()
    assert smeared > plain


def test_exploratory_models_are_separate_from_the_frozen_set():
    frozen = {m.name for m in default_models()}
    exploratory = {m.name for m in exploratory_models()}
    assert frozen == {"seasonal_naive", "seasonal_share_3y", "ets_damped_asinh", "hist_gbm_direct"}
    assert exploratory == {"ets_damped_asinh_smeared", "ets_damped_raw"}
    for model in (ETSSmeared(), ETSRaw()):
        out = model.forecast(lumpy_positive_series(), 12)
        assert out.shape == (12,) and np.all(np.isfinite(out))


def make_mart_db(tmp_path):
    db = tmp_path / "mart.duckdb"
    pattern = [4, 4, 6, 5, 6, 8, 8, 9, 7, 8, 10, 25]
    months = pd.date_range("2016-10-01", "2026-11-01", freq="MS")
    rows = []
    for i, month in enumerate(months):
        value = pattern[i % 12] * 1e6 * (1 + 0.03 * (i // 12))
        provisional = bool(month >= pd.Timestamp("2026-10-01"))
        back = (2026 - month.year) * 12 + (12 - month.month)
        rows.append((month.date(), "070", "contracts", value, value * 0.6, provisional, back))
    con = duckdb.connect(str(db))
    con.execute(
        """create table mart_monthly_obligations(month_start date, agency_code varchar,
           award_type varchar, net_obligations double, net_obligations_excl_large double,
           is_provisional boolean, months_before_snapshot bigint)"""
    )
    con.executemany("insert into mart_monthly_obligations values (?,?,?,?,?,?,?)", rows)
    con.close()
    return db


def test_cli_runs_the_ablation_with_exploratory_models(tmp_path, monkeypatch):
    db = make_mart_db(tmp_path)
    out = tmp_path / "out"
    argv = [
        "run_backtest",
        "--db",
        str(db),
        "--out-dir",
        str(out),
        "--no-mlflow",
        "--series",
        "070_contracts",
        "--measure",
        "net_obligations_excl_large",
        "--include-exploratory",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    main()
    summary = pd.read_csv(out / "net_obligations_excl_large" / "summary.csv")
    assert set(summary["model"]) == {m.name for m in default_models() + exploratory_models()}
    assert (summary["folds"] == 5).all()
