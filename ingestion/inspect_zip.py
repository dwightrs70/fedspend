"""Inspect Award Data Archive zips without extracting them.

Reports, for each CSV inside a zip: compressed/uncompressed size, row count, column count, and
which commonly used columns are present. Writes each file's full column list to a text file so
the schema can be reviewed and designed against real data.

Usage:
    python -m ingestion.inspect_zip data/raw/zips/FY2026_070_Contracts_Full_20261106.zip
    python -m ingestion.inspect_zip data/raw/zips/*Delta*.zip --out data/discovery
"""

from __future__ import annotations

import argparse
import csv
import io
import zipfile
from pathlib import Path
from typing import Any

# Columns we expect to rely on. Names come from memory of the USAspending download layout and
# are *checked here, not assumed*: a "missing" result tells us to look at the real header.
WATCHLIST = [
    "contract_transaction_unique_key",
    "assistance_transaction_unique_key",
    "contract_award_unique_key",
    "assistance_award_unique_key",
    "award_id_piid",
    "award_id_fain",
    "modification_number",
    "federal_action_obligation",
    "total_dollars_obligated",
    "total_obligated_amount",
    "action_date",
    "action_date_fiscal_year",
    "awarding_agency_code",
    "awarding_agency_name",
    "awarding_sub_agency_name",
    "recipient_uei",
    "recipient_name",
    "naics_code",
    "product_or_service_code",
    "cfda_number",
    "correction_delete_ind",
    "last_modified_date",
]


def summarize_member(zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> dict[str, Any]:
    """Stream one CSV member and return its stats. Uses the csv module so quoted newlines
    inside fields don't inflate the row count."""
    with zf.open(info) as raw:
        text = io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
        reader = csv.reader(text)
        header = next(reader, [])
        rows = sum(1 for _ in reader)
    ratio = info.file_size / info.compress_size if info.compress_size else 0.0
    return {
        "member": info.filename,
        "compressed_mb": info.compress_size / 1_000_000,
        "uncompressed_mb": info.file_size / 1_000_000,
        "ratio": ratio,
        "rows": rows,
        "columns": header,
        "watchlist_present": [c for c in WATCHLIST if c in header],
        "watchlist_missing": [c for c in WATCHLIST if c not in header],
    }


def inspect_zip(path: Path) -> list[dict[str, Any]]:
    with zipfile.ZipFile(path) as zf:
        members = [i for i in zf.infolist() if i.filename.lower().endswith(".csv")]
        return [summarize_member(zf, info) for info in members]


def write_columns(out_dir: Path, zip_path: Path, summary: dict[str, Any]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"columns_{zip_path.stem}__{Path(summary['member']).stem}.txt"
    target = out_dir / name
    target.write_text("\n".join(summary["columns"]) + "\n")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zips", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=Path("data/discovery"))
    parser.add_argument("--head", type=int, default=12, help="Show the first N column names")
    args = parser.parse_args()

    for zip_path in args.zips:
        print(f"\n=== {zip_path.name} ===")
        summaries = inspect_zip(zip_path)
        if not summaries:
            print("  (no CSV members found)")
        for s in summaries:
            print(f"  member: {s['member']}")
            print(
                f"    size: {s['compressed_mb']:.1f} MB zipped -> "
                f"{s['uncompressed_mb']:.1f} MB CSV (ratio {s['ratio']:.1f}x)"
            )
            print(f"    rows: {s['rows']:,}   columns: {len(s['columns'])}")
            print(f"    first columns: {', '.join(s['columns'][: args.head])}")
            print(f"    watchlist present: {', '.join(s['watchlist_present']) or '-'}")
            print(f"    watchlist missing: {', '.join(s['watchlist_missing']) or '-'}")
            print(f"    full column list: {write_columns(args.out, zip_path, s)}")


if __name__ == "__main__":
    main()
