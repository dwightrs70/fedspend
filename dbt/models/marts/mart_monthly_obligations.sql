-- Monthly obligations by awarding agency and award type: the input series for forecasting.
-- Grain: one row per month x agency x award type, with zero-filled months (no gaps).
--
-- Dollars are summed from transaction-level federal_action_obligation, so the series is NET
-- dollars (de-obligations reduce it). gross_obligations (positive transactions) and
-- deobligations (negative transactions, kept negative) are provided separately because they
-- behave differently.
--
-- Cautions for modelling:
--   * is_provisional: the month has rows from a Delta file because no Full file exists yet for
--     its fiscal year (currently FY2027). Exclude from training and evaluation.
--   * months_before_snapshot: recent months are incomplete because actions are reported late
--     (closed fiscal years kept gaining rows between snapshots). Drop the last few months.
--   * Rows with a NULL action_date are excluded.
--   * Large transactions (absolute amount >= var large_transaction_threshold_usd, default $250M)
--     are split out: net_obligations_excl_large is the series without them. A fixed nominal
--     threshold means more transactions qualify as prices and budgets grow.
with base as (
    select
        cast(date_trunc('month', f.action_date) as date) as month_start,
        a.agency_code,
        a.agency_name,
        f.award_type,
        f.federal_action_obligation as obligation,
        f.is_provisional
    from {{ ref('fct_transactions') }} f
    join {{ ref('dim_agency') }} a using (agency_key)
    where f.action_date is not null
),

series as (
    select agency_code, max(agency_name) as agency_name, award_type
    from base
    group by agency_code, award_type
),

months as (
    select distinct cast(date_trunc('month', date_day) as date) as month_start
    from {{ ref('dim_date') }}
    where date_day between (select min(month_start) from base)
                       and (select max(month_start) from base)
),

grid as (
    select m.month_start, s.agency_code, s.agency_name, s.award_type
    from months m
    cross join series s
),

monthly as (
    select
        month_start, agency_code, award_type,
        sum(obligation)                                      as net_obligations,
        sum(obligation) filter (where obligation > 0)        as gross_obligations,
        sum(obligation) filter (where obligation < 0)        as deobligations,
        count(*)                                             as n_transactions,
        count(*) filter (where obligation < 0)               as n_deobligation_transactions,
        sum(obligation) filter (
            where abs(obligation) < {{ var('large_transaction_threshold_usd') }}
        )                                                    as net_excl_large,
        sum(obligation) filter (
            where abs(obligation) >= {{ var('large_transaction_threshold_usd') }}
        )                                                    as net_large,
        count(*) filter (
            where abs(obligation) >= {{ var('large_transaction_threshold_usd') }}
        )                                                    as n_large_transactions,
        bool_or(is_provisional)                              as is_provisional
    from base
    group by month_start, agency_code, award_type
),

snapshot as (
    select max(snapshot_date) as latest_snapshot_date from {{ ref('fct_transactions') }}
)

select
    g.month_start,
    d.fiscal_year,
    d.fiscal_quarter,
    d.fiscal_month,
    g.agency_code,
    g.agency_name,
    g.award_type,
    coalesce(m.net_obligations, 0)                           as net_obligations,
    coalesce(m.gross_obligations, 0)                         as gross_obligations,
    coalesce(m.deobligations, 0)                             as deobligations,
    coalesce(m.n_transactions, 0)                            as n_transactions,
    coalesce(m.n_deobligation_transactions, 0)               as n_deobligation_transactions,
    coalesce(m.net_excl_large, 0)                            as net_obligations_excl_large,
    coalesce(m.net_large, 0)                                 as net_large_obligations,
    coalesce(m.n_large_transactions, 0)                      as n_large_transactions,
    coalesce(m.is_provisional, false)                        as is_provisional,
    s.latest_snapshot_date,
    date_diff('month', g.month_start, date_trunc('month', s.latest_snapshot_date))
                                                             as months_before_snapshot
from grid g
left join monthly m
  on m.month_start = g.month_start and m.agency_code = g.agency_code
 and m.award_type = g.award_type
join {{ ref('dim_date') }} d on d.date_day = g.month_start
cross join snapshot s
