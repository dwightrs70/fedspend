-- The monthly mart must account for every dollar of dated transactions in the fact table.
with mart as (
    select award_type, sum(net_obligations) as total, sum(n_transactions) as n_rows
    from {{ ref('mart_monthly_obligations') }}
    group by 1
),

fact as (
    select award_type, sum(federal_action_obligation) as total, count(*) as n_rows
    from {{ ref('fct_transactions') }}
    where action_date is not null
    group by 1
)

select coalesce(m.award_type, f.award_type) as award_type,
       m.total as mart_total, f.total as fact_total, m.n_rows as mart_rows, f.n_rows as fact_rows
from mart m
full outer join fact f on m.award_type = f.award_type
where m.total is distinct from f.total or m.n_rows is distinct from f.n_rows
