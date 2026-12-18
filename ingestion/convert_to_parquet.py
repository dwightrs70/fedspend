"""Convert downloaded Award Data Archive zips into raw Parquet (the "bronze" layer).

Design:
- Every source column is kept, as text (all_varchar). Typing, de-duplication and applying
  Delta files all happen later in dbt, so this layer stays an auditable copy of the source.
- Metadata columns are added: _source_zip, _source_member, _snapshot_date, _loaded_at.
- Output is Hive-partitioned so DuckDB, Spark and Databricks can all prune by partition:
    {out}/archive_award_type=contracts/archive_file_kind=full/archive_agency_code=070/
        archive_fiscal_year=2026/archive_snapshot_date=2026-11-06/part-0001.parquet
  Delta files use archive_fiscal_year=All. The "archive_" prefix keeps the partition columns
  from colliding with source columns (the contracts CSV has its own "award_type" column).
- Idempotent: existing outputs are skipped (use --force to rebuild). Files are written to a
  temporary name and renamed, so a crash never leaves a partial Parquet file.
- CSVs are extracted one at a time to a scratch folder and deleted immediately after.

Usage:
    python -m ingestion.convert_to_parquet --dry-run
    python -m ingestion.convert_to_parquet
    python -m ingestion.convert_to_parquet --only Assistance --force
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from ingestion.discover_files import parse_archive_name


def sql_str(value: str) -> str:
    """Quote a string literal for DuckDB SQL (we only ever pass our own file paths and names)."""
    return "'" + value.replace("'", "''") + "'"


def partition_dir(out_dir: Path, parsed: dict[str, str]) -> Path:
    return (
        out_dir
        / f"archive_award_type={parsed['award_type']}"
        / f"archive_file_kind={parsed['file_kind']}"
        / f"archive_agency_code={parsed['agency_code']}"
        / f"archive_fiscal_year={parsed['fiscal_year']}"
        / f"archive_snapshot_date={parsed['snapshot_date']}"
    )


def output_path(out_dir: Path, parsed: dict[str, str], part_number: int) -> Path:
    return partition_dir(out_dir, parsed) / f"part-{part_number:04d}.parquet"


def convert_csv(
    con: duckdb.DuckDBPyConnection,
    csv_path: Path,
    out_path: Path,
    source_zip: str,
    source_member: str,
    snapshot_date: str,
) -> dict[str, Any]:
    """Convert one CSV to Parquet (atomically) and return stats."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    tmp_path.unlink(missing_ok=True)
    try:
        con.execute(
            f"""
            COPY (
                SELECT *,
                       {sql_str(source_zip)} AS _source_zip,
                       {sql_str(source_member)} AS _source_member,
                       {sql_str(snapshot_date)} AS _snapshot_date,
                       current_timestamp AS _loaded_at
                FROM read_csv({sql_str(str(csv_path))}, header = true, all_varchar = true)
            ) TO {sql_str(str(tmp_path))} (FORMAT parquet, COMPRESSION zstd)
            """
        )
        # hive_partitioning=false: count only the columns physically in the file.
        source = f"read_parquet({sql_str(str(tmp_path))}, hive_partitioning = false)"
        rows = con.execute(f"SELECT count(*) FROM {source}").fetchone()[0]
        columns = len(con.execute(f"DESCRIBE SELECT * FROM {source}").fetchall())
        size = tmp_path.stat().st_size
        tmp_path.replace(out_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    return {"rows": rows, "columns": columns, "parquet_bytes": size}


def convert_zip(
    con: duckdb.DuckDBPyConnection,
    zip_path: Path,
    out_dir: Path,
    scratch_dir: Path,
    force: bool = False,
) -> list[dict[str, Any]]:
    """Convert every CSV in one zip. Returns one stats dict per CSV member."""
    parsed = parse_archive_name(zip_path.name)
    if parsed is None:
        raise ValueError(f"Unrecognized archive name: {zip_path.name}")

    results: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_path) as zf:
        members = sorted(
            (i for i in zf.infolist() if i.filename.lower().endswith(".csv")),
            key=lambda i: i.filename,
        )
        for number, info in enumerate(members, start=1):
            target = output_path(out_dir, parsed, number)
            record = {"zip": zip_path.name, "member": info.filename, "parquet": str(target)}
            if target.exists() and not force:
                results.append({**record, "status": "skipped"})
                continue
            # Extract under a name we choose (never trust paths inside the zip).
            scratch_csv = scratch_dir / f"member_{number:04d}.csv"
            with zf.open(info) as src, scratch_csv.open("wb") as dst:
                shutil.copyfileobj(src, dst, length=1 << 20)
            try:
                stats = convert_csv(
                    con,
                    scratch_csv,
                    target,
                    source_zip=zip_path.name,
                    source_member=info.filename,
                    snapshot_date=parsed["snapshot_date"],
                )
            finally:
                scratch_csv.unlink(missing_ok=True)
            results.append({**record, "status": "converted", **stats})
    return results


def append_manifest(manifest: Path, entry: dict[str, Any]) -> None:
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("a") as handle:
        handle.write(json.dumps(entry) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zips-dir", type=Path, default=Path("data/raw/zips"))
    parser.add_argument("--out-dir", type=Path, default=Path("data/raw_parquet"))
    parser.add_argument("--scratch-dir", type=Path, default=Path("data/scratch"))
    parser.add_argument("--only", action="append", default=[], help="Substring filter (repeatable)")
    parser.add_argument("--force", action="store_true", help="Rebuild existing outputs")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--memory-limit", default="8GB", help="DuckDB memory limit")
    args = parser.parse_args()

    zips = sorted(args.zips_dir.glob("*.zip"))
    if args.only:
        zips = [z for z in zips if any(token in z.name for token in args.only)]
    print(f"{len(zips)} zip files selected")
    if args.dry_run:
        for z in zips:
            print(f"  {z.name}")
        return

    args.scratch_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"SET memory_limit = {sql_str(args.memory_limit)}")
    manifest = args.out_dir / "manifest.jsonl"
    converted = skipped = 0
    with tempfile.TemporaryDirectory(dir=args.scratch_dir) as tmp:
        for index, zip_path in enumerate(zips, start=1):
            for result in convert_zip(con, zip_path, args.out_dir, Path(tmp), args.force):
                label = f"[{index}/{len(zips)}] {zip_path.name}"
                if result["status"] == "skipped":
                    skipped += 1
                    print(f"{label}: already converted, skipping")
                    continue
                converted += 1
                append_manifest(
                    manifest,
                    {**result, "converted_at": datetime.now(UTC).isoformat(timespec="seconds")},
                )
                print(
                    f"{label}: {result['rows']:,} rows, {result['columns']} columns, "
                    f"{result['parquet_bytes'] / 1_000_000:.1f} MB Parquet"
                )
    print(f"Done: {converted} converted, {skipped} skipped")


if __name__ == "__main__":
    main()
