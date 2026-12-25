-- Periodic snapshot fact: one row per award per archive snapshot (grain: award_key, snapshot_date).
--
-- Source quirk (contracts): total_dollars_obligated on a transaction row is the award's cumulative
-- total as of when THAT ROW was last modified, so rows untouched for years keep stale totals and
-- one award can carry many different totals within a single snapshot. The most recently modified
-- row carries the freshest total, so that is the value used here (it reproduced the sum of the
-- award's transaction obligations for 92.7% of inconsistent contract awards in the 2026-12-06
-- snapshot, versus 38.7% for max()). Assistance totals were identical on every row.
-- Outlay totals are NULL on many rows (about 67% of contracts, 32% of assistance).
--
-- sum_transaction_obligations is the sum of the transactions we can see in that snapshot. It can
-- fall short of the reported total for awards that began before our earliest fiscal year.
with rows_all as (
    select award_key, award_type, snapshot_date, transaction_key, archive_file_kind,
           federal_action_obligation, total_obligated_amount, total_outlayed_amount,
           last_modified_at
    from {{ ref('stg_contracts_transactions') }}
    union all
    select award_key, award_type, snapshot_date, transaction_key, archive_file_kind,
           federal_action_obligation, total_obligated_amount, total_outlayed_amount,
           last_modified_at
    from {{ ref('stg_assistance_transactions') }}
),

reported as (
    select
        award_key, award_type, snapshot_date,
        arg_max(total_obligated_amount, last_modified_at)
            filter (where total_obligated_amount is not null)   as total_obligated_amount,
        max(last_modified_at)
            filter (where total_obligated_amount is not null)   as total_obligated_as_of,
        arg_max(total_outlayed_amount, last_modified_at)
            filter (where total_outlayed_amount is not null)    as total_outlayed_amount,
        count(distinct total_obligated_amount)                  as n_distinct_total_obligated,
        count(distinct total_outlayed_amount)                   as n_distinct_total_outlayed
    from rows_all
    where award_key is not null
    group by award_key, award_type, snapshot_date
),

-- A transaction can appear in both the Full and the Delta file of one snapshot: count it once.
transactions as (
    select *
    from rows_all
    where award_key is not null
    qualify row_number() over (
        partition by snapshot_date, transaction_key
        order by case when archive_file_kind = 'full' then 0 else 1 end
    ) = 1
),

visible as (
    select award_key, award_type, snapshot_date,
           sum(federal_action_obligation) as sum_transaction_obligations,
           count(*)                       as n_transaction_rows
    from transactions
    group by award_key, award_type, snapshot_date
)

select r.*, v.sum_transaction_obligations, v.n_transaction_rows
from reported r
join visible v using (award_key, award_type, snapshot_date)
