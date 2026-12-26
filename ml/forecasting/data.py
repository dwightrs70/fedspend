"""Load the monthly obligation series from the dbt mart."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

DEFAULT_DB = Path("data/fedspend.duckdb")


def load_series(
    db_path: Path | str = DEFAULT_DB, min_months_before_snapshot: int = 3
) -> dict[str, pd.Series]:
    """Return {series_name: monthly net obligations in $ millions}.

    Only complete months are returned: not provisional (FY2027 rows come from a Delta file) and
    at least `min_months_before_snapshot` months before the snapshot (late reporting makes the
    most recent months incomplete). Series names look like '070_contracts'.
    """
    con = duckdb.connect(str(db_path), read_only=True)
    frame = con.execute(
        """
        select month_start, agency_code || '_' || award_type as series,
               net_obligations / 1e6 as net_m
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
