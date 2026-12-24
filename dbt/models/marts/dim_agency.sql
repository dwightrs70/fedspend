-- One row per awarding agency + sub-agency name combination seen in the current-state data.
-- Names are matched as reported; the most common agency name is used when variants exist.
with combined as (
    select awarding_agency_code, awarding_agency_name, awarding_sub_agency_name
    from {{ ref('int_assistance_current') }}
    union all
    select awarding_agency_code, awarding_agency_name, awarding_sub_agency_name
    from {{ ref('int_contracts_current') }}
)

select
    {{ agency_key('awarding_agency_code', 'awarding_sub_agency_name') }} as agency_key,
    awarding_agency_code                                                 as agency_code,
    mode(awarding_agency_name)                                           as agency_name,
    awarding_sub_agency_name                                             as sub_agency_name
from combined
group by awarding_agency_code, awarding_sub_agency_name
