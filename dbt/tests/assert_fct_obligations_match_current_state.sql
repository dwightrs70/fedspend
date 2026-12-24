-- The fact table must carry exactly the obligations in the current-state models.
with fact as (
    select award_type, count(*) as n_rows, sum(federal_action_obligation) as total
    from {{ ref('fct_transactions') }}
    group by 1
),

source as (
    select 'contracts' as award_type, count(*) as n_rows, sum(federal_action_obligation) as total
    from {{ ref('int_contracts_current') }}
    union all
    select 'assistance', count(*), sum(federal_action_obligation)
    from {{ ref('int_assistance_current') }}
)

select s.award_type, s.n_rows as source_rows, f.n_rows as fact_rows,
       s.total as source_total, f.total as fact_total
from source s
left join fact f using (award_type)
where f.n_rows is distinct from s.n_rows
   or f.total is distinct from s.total
