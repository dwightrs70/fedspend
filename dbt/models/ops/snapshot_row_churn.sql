-- For every pair of snapshots that both contain a given archive file (same award type, agency,
-- kind and fiscal year): how many transaction keys were added or removed from one snapshot
-- to the next. Source files get replaced monthly, so this history exists only because we keep
-- every snapshot.
with keys as (
    select award_type, archive_agency_code as agency_code, archive_file_kind as file_kind,
           archive_fiscal_year as fiscal_year, snapshot_date, transaction_key
    from {{ ref('stg_assistance_transactions') }}
    union all
    select award_type, archive_agency_code, archive_file_kind,
           archive_fiscal_year, snapshot_date, transaction_key
    from {{ ref('stg_contracts_transactions') }}
),

row_counts as (
    select award_type, agency_code, file_kind, fiscal_year, snapshot_date, count(*) as n_rows
    from keys
    group by 1, 2, 3, 4, 5
),

pairs as (
    select a.award_type, a.agency_code, a.file_kind, a.fiscal_year,
           a.snapshot_date as from_snapshot,
           min(b.snapshot_date) as to_snapshot
    from row_counts a
    join row_counts b
      on a.award_type = b.award_type and a.agency_code = b.agency_code
     and a.file_kind = b.file_kind and a.fiscal_year = b.fiscal_year
     and b.snapshot_date > a.snapshot_date
    group by 1, 2, 3, 4, 5
),

removed as (
    select p.award_type, p.agency_code, p.file_kind, p.fiscal_year, p.from_snapshot,
           count(*) as rows_removed
    from pairs p
    join keys f
      on f.award_type = p.award_type and f.agency_code = p.agency_code
     and f.file_kind = p.file_kind and f.fiscal_year = p.fiscal_year
     and f.snapshot_date = p.from_snapshot
    left join keys t
      on t.award_type = p.award_type and t.agency_code = p.agency_code
     and t.file_kind = p.file_kind and t.fiscal_year = p.fiscal_year
     and t.snapshot_date = p.to_snapshot and t.transaction_key = f.transaction_key
    where t.transaction_key is null
    group by 1, 2, 3, 4, 5
),

added as (
    select p.award_type, p.agency_code, p.file_kind, p.fiscal_year, p.from_snapshot,
           count(*) as rows_added
    from pairs p
    join keys t
      on t.award_type = p.award_type and t.agency_code = p.agency_code
     and t.file_kind = p.file_kind and t.fiscal_year = p.fiscal_year
     and t.snapshot_date = p.to_snapshot
    left join keys f
      on f.award_type = p.award_type and f.agency_code = p.agency_code
     and f.file_kind = p.file_kind and f.fiscal_year = p.fiscal_year
     and f.snapshot_date = p.from_snapshot and f.transaction_key = t.transaction_key
    where f.transaction_key is null
    group by 1, 2, 3, 4, 5
)

select
    p.award_type, p.agency_code, p.file_kind, p.fiscal_year,
    p.from_snapshot, p.to_snapshot,
    f.n_rows as rows_from,
    t.n_rows as rows_to,
    coalesce(r.rows_removed, 0) as rows_removed,
    coalesce(a.rows_added, 0) as rows_added,
    round(coalesce(r.rows_removed, 0) * 1.0 / f.n_rows, 4) as removed_share
from pairs p
join row_counts f
  on f.award_type = p.award_type and f.agency_code = p.agency_code and f.file_kind = p.file_kind
 and f.fiscal_year = p.fiscal_year and f.snapshot_date = p.from_snapshot
join row_counts t
  on t.award_type = p.award_type and t.agency_code = p.agency_code and t.file_kind = p.file_kind
 and t.fiscal_year = p.fiscal_year and t.snapshot_date = p.to_snapshot
left join removed r
  on r.award_type = p.award_type and r.agency_code = p.agency_code and r.file_kind = p.file_kind
 and r.fiscal_year = p.fiscal_year and r.from_snapshot = p.from_snapshot
left join added a
  on a.award_type = p.award_type and a.agency_code = p.agency_code and a.file_kind = p.file_kind
 and a.fiscal_year = p.fiscal_year and a.from_snapshot = p.from_snapshot
