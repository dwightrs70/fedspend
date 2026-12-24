-- One row per transaction in the current state (grain: transaction_key).
-- Measure: federal_action_obligation (the amount of THIS transaction). Award-level totals repeat
-- on every transaction row in the source, so summing them would multiply them; they live in
-- fct_award_snapshots instead.
with txns as (
    select transaction_key, award_key, award_type, action_date, action_fiscal_year,
           federal_action_obligation, awarding_agency_code, awarding_sub_agency_name,
           recipient_uei, recipient_name, naics_code, product_or_service_code,
           snapshot_date, archive_file_kind, is_provisional
    from {{ ref('int_contracts_current') }}
    union all by name
    select transaction_key, award_key, award_type, action_date, action_fiscal_year,
           federal_action_obligation, awarding_agency_code, awarding_sub_agency_name,
           recipient_uei, recipient_name, cfda_number,
           snapshot_date, archive_file_kind, is_provisional
    from {{ ref('int_assistance_current') }}
),

keyed as (
    select *, {{ recipient_id('recipient_uei', 'recipient_name') }} as recipient_id
    from txns
)

select
    t.transaction_key,
    t.award_key,
    t.award_type,
    t.action_date,
    t.action_fiscal_year,
    {{ agency_key('t.awarding_agency_code', 't.awarding_sub_agency_name') }} as agency_key,
    r.recipient_key,
    t.federal_action_obligation,
    t.naics_code,
    t.product_or_service_code,
    t.cfda_number,
    t.snapshot_date,
    t.archive_file_kind as source_file_kind,
    t.is_provisional
from keyed t
left join {{ ref('dim_recipient') }} r
  on r.recipient_id = t.recipient_id
 and t.snapshot_date >= r.valid_from
 and (r.valid_to is null or t.snapshot_date < r.valid_to)
