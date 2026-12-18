import zipfile
from pathlib import Path

from ingestion.inspect_zip import inspect_zip

CSV_TEXT = (
    "contract_transaction_unique_key,action_date,federal_action_obligation,recipient_name\n"
    'k1,2025-10-01,100.50,"ACME, INC."\n'
    'k2,2025-10-02,-20.00,"Multi\nLine Co"\n'
)


def make_zip(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("FY2026_070_Contracts_Full_1.csv", CSV_TEXT)
        zf.writestr("README.txt", "not a csv")
    return path


def test_inspect_zip_counts_rows_and_columns(tmp_path: Path):
    summaries = inspect_zip(make_zip(tmp_path / "x.zip"))
    assert len(summaries) == 1  # README.txt is ignored
    s = summaries[0]
    assert s["rows"] == 2  # quoted newline does not add a row
    assert s["columns"][0] == "contract_transaction_unique_key"
    assert "action_date" in s["watchlist_present"]
    assert "naics_code" in s["watchlist_missing"]
    assert s["uncompressed_mb"] > 0
