# Source data notes: USAspending Award Data Archive

Working notes on how the source behaves, what we observed, and the design decisions that follow.
Last updated 2026-12-19. Evidence comes from two monthly snapshots (2026-11-06 and 2026-12-06).

**Scope caveat:** most row-level findings below come from a single slice, DHS assistance (grants and
similar), mainly FY2026 and FY2027. They have not yet been checked against contracts or Treasury
files. Treat them as observations about that slice until we verify otherwise.

## 1. The source

- **What:** the Award Data Archive on USAspending.gov, published by Treasury's Bureau of the Fiscal
  Service. Monthly zipped CSVs per agency, award type (contracts or assistance), and fiscal year.
- **Two file kinds:** *Full* (one fiscal year, up to the date the file was prepared) and *Delta*
  (one file per agency and award type, covering all fiscal years).
- **File names:** `FY{year|(All)}_{agency}_{Contracts|Assistance}_{Full|Delta}_{YYYYMMDD}.zip`.
  The CSV inside carries a different date than the zip name, so the snapshot date is taken from
  the zip name.
- **Access:** no authentication. The USAspending data catalog leaves its license and rights fields
  blank, so we describe the data as public data from USAspending.gov and make no license claim.
- **Website description of Deltas:** new, modified, and deleted data since the previous month's
  files were generated. `correction_delete_ind`: `C` modified, `D` deleted, blank added.

## 2. What we observed

| # | Observation | Evidence | Confidence |
|---|---|---|---|
| 1 | Each snapshot lists one Full file per fiscal year plus one `FY(All)` Delta per agency and type. | Discovery CSVs for both snapshots. | High |
| 2 | The 2026-11-06 snapshot files became unreachable (HTTP 403) while 2026-12-06 files on the same connection worked. This is consistent with each snapshot replacing the last. | Direct tests of several Nov 6 URLs (FY2023, FY2026, FY2027) versus a Dec 6 URL. | Medium: only a few files tested |
| 3 | The Dec 6 listing has no FY2027 Full files (the Nov 6 listing did). The API returns only the Delta for FY2027. | API responses for all four agency/type pairs. | High |
| 4 | Full files, Nov to Dec (DHS assistance, FY2026): 63,980 to 67,131 rows; 3,151 added; none removed. Net row counts for other closed years: contracts gain a few late rows (DHS FY2024 +1, FY2025 +5, FY2026 +65; Treasury FY2026 +159) and Treasury FY2025 contracts lost one net row, so removals do happen in Full files. Assistance FY2024 and FY2025 had no net change. | Row-level comparison (DHS assistance); row counts from the converter run (others). | High for the counts; gross adds and removals unknown for the net figures |
| 5 | 43,584 existing rows (68%) changed between snapshots, mostly award-level totals repeated on every transaction row (outlays, obligated amount, COVID and IIJA supplemental amounts, funding account lists). `last_modified_date` did **not** change when they did. | Column-level comparison of 116 columns. | High (this slice) |
| 6 | Recipient names change between snapshots (6 rows for `recipient_name`, 1,183 for `recipient_parent_name`). | Same comparison. | High (this slice) |
| 7 | Within one snapshot, every row shared by the Full and the Delta is identical in all columns. | 38,909 rows (Nov) and 65,610 rows (Dec) compared. | High (this slice) |
| 8 | The Delta is not a small change list. For FY2026 it holds about 61% (Nov) and 98% (Dec) of the Full file's rows, including 18,903 rows identical to the previous snapshot's Full. | Overlap analysis. | High (this slice) |
| 9 | Delta membership works at the award level: all 1,521 FY2026 Full rows absent from the Delta belong to awards with no rows in the Delta, and 18,854 of the 18,903 unchanged Delta rows belong to awards with no new or changed rows. Whatever triggers inclusion is not visible in the CSV columns. | Award-level joins. | High (this slice) |
| 10 | The Delta grows: 273,137 rows (Nov) to 389,589 rows (Dec) for DHS assistance across all fiscal years. It spans FY2013 to FY2027. | Row counts. | High (this slice) |
| 11 | Indicator values seen: blank, `C`, and `L`. No `D` rows. `L` appears only on FY2013 to FY2018 rows (1,872 in Nov). Treasury's DAIMS v1.2 release notes describe `L` as a deprecated legacy flag. | Indicator counts by fiscal year; DAIMS notes. | High for counts; medium for the explanation |
| 12 | FY2027 rows can vanish from the Delta between snapshots: 940 of 4,976 Nov rows (19%) are absent in Dec, versus 191 of 38,909 (0.5%) for FY2026. 893 of the 940 share one action date (2026-10-12). Only 29 (3%) have a look-alike under a different key, so re-keying does not explain it. None was flagged `D`. | Anti-join and look-alike tests. | High for the counts; cause unknown |
| 13 | The Dec Delta carries FY2027 rows from the start of the year (action dates from 2026-10-01), so it is cumulative for the current year. | Min and max action dates. | High (this slice) |
| 14 | Request bursts were blocked: 13 files returned 403 and were later fetched manually from another connection. The cause (rate limiting or IP blocking) is not established. | Downloader output. | Low on cause |
| 15 | Delta size swings from month to month: Nov to Dec row counts grew 7.5x (Treasury assistance), 3.3x (Treasury contracts), 7.1x (DHS contracts) and 1.4x (DHS assistance). This is not a steady monthly increment. | Converter row counts for all four Delta files in both snapshots. | High |
| 16 | The contracts Delta carries two columns the Full files lack: `correction_delete_ind` and `agency_id` (the assistance Delta adds only the indicator). The raw layer keeps both; staging ignores `agency_id`. | Column comparison of converted Parquet. | High |
| 17 | Row volumes show breaks that matter for forecasting (row counts, not dollars): DHS contracts FY2017 has 155,480 rows versus 78,102 in FY2018 and 53,000 to 67,000 afterwards; DHS assistance steps up in FY2020 (86,298 versus 46,667) and spikes in FY2025 (194,952 versus 77,609 in FY2024); Treasury assistance goes 964 (FY2019), 4,377 (FY2020), 19,205 (FY2021). Causes not investigated. | Converter row counts. | High for the counts; causes unknown |
| 18 | Contract award totals (`total_dollars_obligated`) differ between rows of the same award within one snapshot for 15% (Dec 6) to 23% (Nov 6) of awards, and one award has 178 distinct values. The value on a row matches the award's cumulative obligation as of that row's `last_modified_date`. The row with the latest `last_modified_date` equals the sum of the award's visible transaction obligations for 92.7% of inconsistent awards in the Dec 6 snapshot (91.6% for the latest action date, 38.7% for the maximum). Assistance totals were identical on every row (0 of 518,419 award-snapshots). | Award-level comparisons; two worked examples. The Nov 6 percentages are not meaningful because that snapshot only has FY2024 to FY2026 Full files. | High for the pattern; the "as of last modification" reading is an inference |
| 19 | Total columns are often empty: `total_dollars_obligated` is NULL on 10.7% of current-state contract rows; the outlaid total is NULL on 67.2% of contract rows and 32.1% of assistance rows. | Current-state models. | High |

**Where the website text and our data disagree:** the Delta is described as holding only
changes since last month. We see a large, growing, award-level set that includes unchanged rows.
We have not found out why. The likely explanation is that "since last month" refers to an
internal update timestamp we cannot see in the files. This is an untested hypothesis.

## 3. Design decisions that follow

1. **Raw layer is append-only and keyed by snapshot.** The source appears to publish only the
   latest snapshot, so history exists only because we keep it. Zips are retained, checksummed in a
   manifest, and backed up. Converted Parquet is partitioned by `archive_snapshot_date`.
2. **Closed fiscal years: current state = the latest snapshot's Full file.** The Delta adds
   nothing for these years. "Present in the Delta" is never used as a "changed" flag.
3. **FY2027 (no Full file): use the latest Delta and mark it provisional.** Keep each snapshot's
   version, and add a churn model that records rows present in one snapshot and absent in the
   next, with a data quality test on the rate.
4. **Transaction grain for facts; award-level totals live in an award snapshot table.** Award totals sit
   on every transaction row, so summing them across rows multiplies them. For contracts the total
   varies by row, so the value from the most recently modified row is used (observation 18).
5. **Snapshot-dated award totals.** Outlays change every month and old snapshots disappear, so
   keeping them preserves an outlay history we could not rebuild.
6. **Recipient dimension is Type 2.** Names change between snapshots (observation 6).
7. **Indicator handling:** keep `correction_delete_ind` raw. Ignore `L`. If a `D` row appears in a
   Delta-only year, exclude that key from current state.
8. **Types:** the raw layer stays all text; typing and validation happen in dbt staging. Treasury's
   2026 data standards notes mention an assistance-type rule change effective 2026-10-01, so
   FY2027 may have different allowed values. Not yet examined.
9. **Staging assumes at least one Delta file has been converted,** because Deltas supply `correction_delete_ind`.
10. **Pipeline checks:** an expected-files test (every agency, type, and closed fiscal year must be
   present in a snapshot) and a freshness check against the snapshot date.

## 4. Open questions

- What decides Delta membership, and why did FY2027 rows vanish? Do the same patterns hold for
  contracts and for Treasury?
- How long does a snapshot stay available? (Only a few Nov 6 URLs were tested.)
- Why does `award_id_uri` differ in 33,651 rows between snapshots? Not yet inspected.
- The API's `awards/last_updated` and `references/data_dictionary` endpoints could support
  freshness checks and generated column documentation. Their response shapes are unverified.

## 5. Ingestion etiquette

The file host blocked a burst of requests. The downloader should pace requests with jitter, stop
after several consecutive 403 responses with a message that says access may be blocked rather than
that files are missing, and never try to rotate addresses to get around a block. Already
downloaded files are skipped before any request is made.

## 6. References

- USAspending Award Data Archive page (text on Full and Delta files, quoted in the project
  discussion) and the USAspending data catalog (`USAspending-data-catalog.json`).
- Treasury DAIMS v1.2 release notes (deprecation of the legacy `L` flag):
  https://fiscal.treasury.gov/files/data-transparency/daims-release-notes-v1.2.pdf
- USDA guidance on deleting assistance records (delete by resubmitting with indicator `D`):
  https://nfc.usda.gov/FSS/ClientServices/FMS/DATA_Act/documents/USDA_Reporting_Instructions/DeletingRecords_USAspending.pdf
