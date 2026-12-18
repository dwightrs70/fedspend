import zipfile
from pathlib import Path

import duckdb

from ingestion.convert_to_parquet import convert_zip, output_path, sql_str

CSV_TEXT = (
    "correction_delete_ind,assistance_transaction_unique_key,federal_action_obligation\n"
    ",k1,100.50\n"
    'C,k2,"-20.00"\n'
    ',"k,3",007\n'
)


def make_zip(path: Path, csv_names=("FY(All)_070_Assistance_Delta_20261108_1.csv",)) -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name in csv_names:
            zf.writestr(name, CSV_TEXT)
    return path


def test_sql_str_escapes_quotes():
    assert sql_str("a'b") == "'a''b'"


def test_output_path_is_hive_partitioned(tmp_path: Path):
    parsed = {
        "award_type": "contracts",
        "file_kind": "full",
        "agency_code": "070",
        "fiscal_year": "2026",
        "snapshot_date": "2026-11-06",
    }
    path = output_path(tmp_path, parsed, 1)
    assert path.relative_to(tmp_path).as_posix() == (
        "archive_award_type=contracts/archive_file_kind=full/archive_agency_code=070/"
        "archive_fiscal_year=2026/archive_snapshot_date=2026-11-06/part-0001.parquet"
    )


def test_convert_zip_keeps_all_columns_as_text_and_adds_metadata(tmp_path: Path):
    zip_path = make_zip(tmp_path / "FY(All)_070_Assistance_Delta_20261106.zip")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    con = duckdb.connect()

    results = convert_zip(con, zip_path, tmp_path / "out", scratch)

    assert len(results) == 1 and results[0]["status"] == "converted"
    assert results[0]["rows"] == 3
    assert results[0]["columns"] == 3 + 4  # source columns + 4 metadata columns
    assert "archive_fiscal_year=All" in results[0]["parquet"]
    assert not list(scratch.iterdir())  # extracted CSV was cleaned up

    rows = con.execute(
        f"SELECT * FROM read_parquet({sql_str(results[0]['parquet'])}, "
        "hive_partitioning = false) ORDER BY 2"
    ).fetchall()
    cols = [d[0] for d in con.description]
    assert cols[:3] == [
        "correction_delete_ind",
        "assistance_transaction_unique_key",
        "federal_action_obligation",
    ]
    assert cols[3:7] == ["_source_zip", "_source_member", "_snapshot_date", "_loaded_at"]
    by_key = {r[1]: r for r in rows}
    assert by_key["k,3"][2] == "007"  # leading zeros preserved: text, not numeric
    assert by_key["k1"][0] is None  # empty indicator stays NULL
    assert by_key["k1"][3] == zip_path.name and by_key["k1"][5] == "2026-11-06"


def test_convert_zip_is_idempotent_and_force_rebuilds(tmp_path: Path):
    zip_path = make_zip(tmp_path / "FY2026_070_Contracts_Full_20261106.zip", ("a_1.csv", "a_2.csv"))
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    con = duckdb.connect()
    out = tmp_path / "out"

    first = convert_zip(con, zip_path, out, scratch)
    assert [r["status"] for r in first] == ["converted", "converted"]
    assert first[0]["parquet"].endswith("part-0001.parquet")
    assert first[1]["parquet"].endswith("part-0002.parquet")

    second = convert_zip(con, zip_path, out, scratch)
    assert [r["status"] for r in second] == ["skipped", "skipped"]

    third = convert_zip(con, zip_path, out, scratch, force=True)
    assert [r["status"] for r in third] == ["converted", "converted"]
    assert not list(out.rglob("*.tmp"))


def test_dataset_reads_with_partitions_even_when_source_has_award_type_column(tmp_path: Path):
    """The contracts CSV has its own award_type column; partition keys must not collide."""
    csv_text = "contract_transaction_unique_key,award_type\nk1,DEFINITIVE CONTRACT\n"
    zip_path = tmp_path / "FY2026_070_Contracts_Full_20261106.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("FY2026_070_Contracts_Full_20261108_1.csv", csv_text)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    con = duckdb.connect()
    convert_zip(con, zip_path, tmp_path / "out", scratch)

    glob = sql_str(str(tmp_path / "out" / "**" / "*.parquet"))
    row = con.execute(
        f"SELECT award_type, archive_award_type, archive_fiscal_year, archive_snapshot_date "
        f"FROM read_parquet({glob}, hive_partitioning = true)"
    ).fetchone()
    assert row[0] == "DEFINITIVE CONTRACT"  # the source column
    assert row[1] == "contracts"  # the partition column
    assert row[2] == 2026
    assert str(row[3]) == "2026-11-06"
