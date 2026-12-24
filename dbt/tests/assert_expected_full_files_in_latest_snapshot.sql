-- Fails (returns rows) if the latest snapshot is missing a Full file we expect: every agency x
-- award type x fiscal year from expected_first_fiscal_year to expected_last_closed_fiscal_year.
-- Guards against a listing quietly dropping files (as the current-year Full files did).
with latest as (
    select max(snapshot_date) as snapshot_date from {{ ref('stg_archive_files') }}
),

expected as (
    select a.agency_code, t.award_type, y.fiscal_year
    from (select unnest({{ var('expected_agencies') }}) as agency_code) a
    cross join (select unnest({{ var('expected_award_types') }}) as award_type) t
    cross join (
        select unnest(range({{ var('expected_first_fiscal_year') }},
                            {{ var('expected_last_closed_fiscal_year') }} + 1)) as fiscal_year
    ) y
),

present as (
    select distinct f.archive_agency_code as agency_code, f.award_type,
           f.archive_fiscal_year_int as fiscal_year
    from {{ ref('stg_archive_files') }} f
    join latest l on f.snapshot_date = l.snapshot_date
    where f.archive_file_kind = 'full'
)

select e.agency_code, e.award_type, e.fiscal_year, (select snapshot_date from latest) as snapshot
from expected e
left join present p
  on p.agency_code = e.agency_code and p.award_type = e.award_type
 and p.fiscal_year = e.fiscal_year
where p.agency_code is null
