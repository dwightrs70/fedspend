-- One row per transaction per archive file (Full and Delta, every snapshot).
-- Only commonly used columns are typed here; the remaining ~280 columns stay in the raw layer.
select
    'contracts'                                                     as award_type,
    contract_transaction_unique_key                                 as transaction_key,
    contract_award_unique_key                                       as award_key,
    award_id_piid,
    modification_number,
    try_cast(federal_action_obligation as decimal(20, 2))           as federal_action_obligation,
    try_cast(total_dollars_obligated as decimal(20, 2))             as total_obligated_amount,
    try_cast(total_outlayed_amount_for_overall_award as decimal(20, 2))
                                                                    as total_outlayed_amount,
    try_cast(action_date as date)                                   as action_date,
    try_cast(action_date_fiscal_year as integer)                    as action_fiscal_year,
    awarding_agency_code,
    awarding_agency_name,
    awarding_sub_agency_name,
    recipient_uei,
    recipient_name,
    naics_code,
    product_or_service_code,
    try_cast(left(last_modified_date, 19) as timestamp)             as last_modified_at,
    correction_delete_ind,
    archive_file_kind,
    archive_agency_code,
    archive_fiscal_year,
    try_cast(archive_fiscal_year as integer)                        as archive_fiscal_year_int,
    cast(archive_snapshot_date as date)                             as snapshot_date,
    _source_zip,
    _loaded_at
from {{ source('raw', 'contracts') }}
