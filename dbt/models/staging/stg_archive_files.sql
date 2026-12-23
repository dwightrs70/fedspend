-- One row per archive file that has been loaded (award type, agency, kind, fiscal year, snapshot).
-- Used by the expected-files test and for operational reporting.
select distinct award_type, archive_agency_code, archive_file_kind, archive_fiscal_year,
       archive_fiscal_year_int, snapshot_date
from {{ ref('stg_assistance_transactions') }}
union all
select distinct award_type, archive_agency_code, archive_file_kind, archive_fiscal_year,
       archive_fiscal_year_int, snapshot_date
from {{ ref('stg_contracts_transactions') }}
