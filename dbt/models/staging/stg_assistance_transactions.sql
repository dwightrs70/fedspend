-- One row per transaction per archive file (Full and Delta, every snapshot).
-- Raw text is typed here; try_cast turns unparseable values into NULL instead of failing the
-- whole run, and the schema tests watch for unexpected NULLs.
select
    'assistance'                                                    as award_type,
    assistance_transaction_unique_key                               as transaction_key,
    assistance_award_unique_key                                     as award_key,
    award_id_fain,
    modification_number,
    try_cast(federal_action_obligation as decimal(20, 2))           as federal_action_obligation,
    try_cast(total_obligated_amount as decimal(20, 2))              as total_obligated_amount,
    try_cast(total_outlayed_amount_for_overall_award as decimal(20, 2))
                                                                    as total_outlayed_amount,
    try_cast(action_date as date)                                   as action_date,
    try_cast(action_date_fiscal_year as integer)                    as action_fiscal_year,
    awarding_agency_code,
    awarding_agency_name,
    awarding_sub_agency_name,
    recipient_uei,
    recipient_name,
    recipient_parent_name,
    cfda_number,
    try_cast(left(last_modified_date, 19) as timestamp)             as last_modified_at,
    correction_delete_ind,
    archive_file_kind,
    archive_agency_code,
    archive_fiscal_year,
    try_cast(archive_fiscal_year as integer)                        as archive_fiscal_year_int,
    cast(archive_snapshot_date as date)                             as snapshot_date,
    _source_zip,
    _loaded_at
from {{ source('raw', 'assistance') }}
