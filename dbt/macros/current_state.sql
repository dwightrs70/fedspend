{#
  Current state of the transactions in a staging relation (see docs/source-data-notes.md).

  Rule:
  1. For each agency and fiscal year that has a Full file, use the Full file from the LATEST
     snapshot that has one. Delta rows add nothing for these years (identical within a snapshot).
  2. For fiscal years AFTER the latest Full year (currently FY2027, which has no Full file),
     use the latest Delta snapshot and flag the rows as provisional. Delta rows for older
     years (before our Full range) are ignored: the Delta holds only an award-level subset.
  3. Delta rows flagged 'D' (deleted) are excluded. The 'L' flag is legacy and ignored.
#}
{% macro current_state(relation) %}
with all_rows as (
    select * from {{ relation }}
),

full_coverage as (
    select archive_agency_code, archive_fiscal_year_int as fiscal_year,
           max(snapshot_date) as latest_full_snapshot
    from all_rows
    where archive_file_kind = 'full'
    group by 1, 2
),

max_full_year as (
    select archive_agency_code, max(fiscal_year) as max_full_year
    from full_coverage
    group by 1
),

latest_delta as (
    select archive_agency_code, max(snapshot_date) as latest_delta_snapshot
    from all_rows
    where archive_file_kind = 'delta'
    group by 1
),

from_full as (
    select r.*, false as is_provisional
    from all_rows r
    join full_coverage c
      on r.archive_agency_code = c.archive_agency_code
     and r.archive_fiscal_year_int = c.fiscal_year
     and r.snapshot_date = c.latest_full_snapshot
    where r.archive_file_kind = 'full'
),

from_delta as (
    select r.*, true as is_provisional
    from all_rows r
    join latest_delta d
      on r.archive_agency_code = d.archive_agency_code
     and r.snapshot_date = d.latest_delta_snapshot
    left join max_full_year m
      on r.archive_agency_code = m.archive_agency_code
    where r.archive_file_kind = 'delta'
      and r.action_fiscal_year > coalesce(m.max_full_year, 0)
      and coalesce(r.correction_delete_ind, '') <> 'D'
)

select * from from_full
union all by name
select * from from_delta
{% endmacro %}
