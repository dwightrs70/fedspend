-- One row per award, from the current-state transactions. Award-level totals are NOT stored
-- here (they change every snapshot); see fct_award_snapshots.
with txns as (
    select award_key, award_type, award_id_piid as award_id, action_date,
           federal_action_obligation, awarding_agency_code, awarding_sub_agency_name,
           {{ recipient_id('recipient_uei', 'recipient_name') }} as recipient_id,
           is_provisional
    from {{ ref('int_contracts_current') }}
    union all
    select award_key, award_type, award_id_fain, action_date,
           federal_action_obligation, awarding_agency_code, awarding_sub_agency_name,
           {{ recipient_id('recipient_uei', 'recipient_name') }},
           is_provisional
    from {{ ref('int_assistance_current') }}
)

select
    award_key,
    any_value(award_type)                           as award_type,
    max(award_id)                                   as award_id,
    arg_max(awarding_agency_code, action_date)      as awarding_agency_code,
    arg_max(awarding_sub_agency_name, action_date)  as awarding_sub_agency_name,
    arg_max(recipient_id, action_date)              as recipient_id,
    min(action_date)                                as first_action_date,
    max(action_date)                                as last_action_date,
    count(*)                                        as n_transactions,
    sum(federal_action_obligation)                  as net_federal_action_obligation,
    bool_or(is_provisional)                         as has_provisional_rows
from txns
where award_key is not null
group by award_key
