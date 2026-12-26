# Data model

A star schema over the current state of DHS and Treasury award transactions, plus a periodic
snapshot fact that preserves award-level totals by snapshot.

```mermaid
erDiagram
    fct_transactions }o--|| dim_award : award_key
    fct_transactions }o--|| dim_agency : agency_key
    fct_transactions }o--o| dim_recipient : recipient_key
    fct_transactions }o--o| dim_date : action_date
    fct_award_snapshots }o--|| dim_award : award_key
    dim_recipient ||--o{ dim_recipient : "versions (Type 2)"
```

## Grain and meaning

| Model | Grain | Notes |
|---|---|---|
| `fct_transactions` | One row per transaction in the current state | Measure: the transaction's own `federal_action_obligation`. `is_provisional` marks rows from a Delta file because no Full file exists yet for that fiscal year (currently FY2027). |
| `fct_award_snapshots` | One row per award per archive snapshot | Preserves award-level obligated and outlaid totals, which change monthly and are only available for past months because we keep every snapshot. The reported total is taken from the most recently modified transaction row (see below); `sum_transaction_obligations` is the sum of the transactions we can see. |
| `dim_award` | One row per award | Latest attributes by action date; first/last action dates; transaction count. No totals (see above). |
| `dim_recipient` | One row per recipient version (Type 2) | `valid_from` is the snapshot where a name or parent name was first observed, not the real-world change date. Recipients without a UEI are keyed by upper-cased name and cannot show name changes. |
| `dim_agency` | One row per awarding agency + sub-agency name | Matched on names as reported. |
| `mart_monthly_obligations` | One row per month x agency x award type (zero-filled) | Net, gross and de-obligated dollars from transaction-level obligations; the input series for forecasting. Flags `is_provisional` months and `months_before_snapshot` (recent months are incomplete because of late reporting). Also splits out large transactions (absolute amount at or above the `large_transaction_threshold_usd` var, default $250M): `net_obligations_excl_large`, `net_large_obligations`, `n_large_transactions`. |
| `dim_date` | One row per calendar day, 2012-10-01 to 2028-09-30 | Federal fiscal calendar (the year starts Oct 1). |

## Why award totals are not on the transaction fact

Award-level columns (`total_obligated_amount` or `total_dollars_obligated`, outlays) sit on every
transaction row in the source, so summing them over transactions multiplies them by the number of
rows. Dollars are therefore measured at transaction grain, and award totals are read from
`fct_award_snapshots`.

**Contracts quirk:** the total on a contract transaction row is the award's cumulative total as of
when that row was last modified, so one award can carry many different totals within one snapshot
(15% of contract award-snapshots in 2026-12-06; up to 178 distinct values on one award). In examples
we inspected, rows last modified on the same day carried the same total, and the totals matched the
running sum of obligations at those dates. The snapshot fact therefore uses the value on the most
recently modified row, which equalled the sum of the award's visible transaction obligations for
92.7% of inconsistent awards (versus 38.7% for `max()`). Assistance totals were identical on every
row (0 exceptions in 518,419 award-snapshots).

Outlay totals are NULL on many rows (about 67% of contract rows and 32% of assistance rows in the
current state), so outlay analysis covers only part of the awards.

## Current-state rule (see `dbt/macros/current_state.sql`)

For each agency and fiscal year, use the Full file from the latest snapshot that has one. For fiscal
years after the latest Full year, use the latest Delta and flag rows as provisional. Rows flagged `D`
are excluded. Background and evidence: `docs/source-data-notes.md`.

## Tests that guard the model

- Unique, not-null and relationship tests on every key.
- `assert_fct_obligations_match_current_state`: row counts and obligation totals in the fact equal
  the current-state models.
- `assert_one_current_version_per_recipient`: one current row per recipient and no overlapping
  versions.
- `assert_award_snapshot_grain_is_unique`, and `assert_award_totals_consistent_within_snapshot`
  (warning, assistance only): assistance award totals agree with themselves within a snapshot.
- `assert_monthly_core_plus_large_equals_net`: splitting out large transactions loses no dollars.
- `assert_monthly_obligations_match_fact` and `assert_monthly_obligations_grain_is_unique`: the mart accounts
  for every dated dollar in the fact table, one row per month, agency and award type.
- `assert_expected_full_files_in_latest_snapshot` and `assert_full_file_removals_within_threshold`
  (warning): pipeline-level completeness and churn checks.
