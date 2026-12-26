"""Load the monthly obligation series from the dbt mart."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

DEFAULT_DB = Path("data/fedspend.duckdb")
MEASURES = ("net_obligations", "net_obligations_excl_large")


def load_series(
    db_path: Path | str = DEFAULT_DB,
    min_months_before_snapshot: int = 3,
    measure: str = "net_obligations",
) -> dict[str, pd.Series]:
    """Return {series_name: monthly obligations in $ millions} for the chosen measure.

    measure is 'net_obligations' (all transactions) or 'net_obligations_excl_large' (without
    transactions at or above the mart's large-transaction threshold).

    Only complete months are returned: not provisional (FY2027 rows come from a Delta file) and
    at least `min_months_before_snapshot` months before the snapshot (late reporting makes the
    most recent months incomplete). Series names look like '070_contracts'.
    """
    if measure not in MEASURES:  # the name goes into SQL, so only allow known columns
        raise ValueError(f"Unknown measure {measure!r}; choose from {MEASURES}")
    con = duckdb.connect(str(db_path), read_only=True)
    frame = con.execute(
        f"""
        select month_start, agency_code || '_' || award_type as series,
               {measure} / 1e6 as net_m
        from mart_monthly_obligations
        where not is_provisional and months_before_snapshot >= ?
        order by series, month_start
        """,
        [min_months_before_snapshot],
    ).df()
    con.close()

    series: dict[str, pd.Series] = {}
    for name, group in frame.groupby("series"):
        values = pd.Series(
            group["net_m"].to_numpy(dtype=float),
            index=pd.DatetimeIndex(group["month_start"]),
            name=name,
        ).asfreq("MS")
        if values.isna().any():
            raise ValueError(f"Series {name} has gaps; the mart should be zero-filled")
        series[str(name)] = values
    return series
