-- Periodic snapshot fact: one row per award per archive snapshot (grain: award_key, snapshot_date).
-- Award-level totals (obligated and outlaid amounts) repeat on every transaction row in the
-- source and change month to month, and the source only serves the latest snapshot, so this
-- table preserves the history we have kept.
-- n_distinct_* columns should always be 1; more than 1 means a snapshot disagrees with itself.
with rows as (
    select award_key, award_type, snapshot_date, total_obligated_amount, total_outlayed_amount
    from {{ ref('stg_contracts_transactions') }}
    union all
    select award_key, award_type, snapshot_date, total_obligated_amount, total_outlayed_amount
    from {{ ref('stg_assistance_transactions') }}
)

select
    award_key,
    award_type,
    snapshot_date,
    max(total_obligated_amount)            as total_obligated_amount,
    max(total_outlayed_amount)             as total_outlayed_amount,
    count(distinct total_obligated_amount) as n_distinct_total_obligated,
    count(distinct total_outlayed_amount)  as n_distinct_total_outlayed,
    count(*)                               as n_transaction_rows
from rows
where award_key is not null
group by award_key, award_type, snapshot_date
