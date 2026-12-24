-- Recipients with Type 2 history, built from snapshots.
-- recipient_id is the UEI when present, otherwise an upper-cased name (so rows without a UEI
-- cannot show name changes). One name per recipient per snapshot (the most common value across
-- that snapshot's rows); a new version starts when the name or parent name differs from the
-- previous snapshot. valid_from is the snapshot in which a value was FIRST OBSERVED, not the
-- real-world date of the change, and history is limited to the snapshots we have kept.
with observations as (
    select {{ recipient_id('recipient_uei', 'recipient_name') }} as recipient_id,
           snapshot_date, recipient_name, recipient_parent_name
    from {{ ref('stg_assistance_transactions') }}
    union all
    select {{ recipient_id('recipient_uei', 'recipient_name') }}, snapshot_date,
           recipient_name, cast(null as varchar)
    from {{ ref('stg_contracts_transactions') }}
),

per_snapshot as (
    select recipient_id, snapshot_date,
           mode(recipient_name) as recipient_name,
           mode(recipient_parent_name) as recipient_parent_name
    from observations
    where recipient_id is not null
    group by recipient_id, snapshot_date
),

flagged as (
    select *,
           row_number() over w as snapshot_number,
           lag(recipient_name) over w as prev_name,
           lag(recipient_parent_name) over w as prev_parent
    from per_snapshot
    window w as (partition by recipient_id order by snapshot_date)
),

versions as (
    select recipient_id, recipient_name, recipient_parent_name,
           snapshot_date as valid_from,
           lead(snapshot_date) over (partition by recipient_id order by snapshot_date) as valid_to
    from flagged
    where snapshot_number = 1
       or recipient_name is distinct from prev_name
       or recipient_parent_name is distinct from prev_parent
)

select
    md5(recipient_id || '|' || cast(valid_from as varchar)) as recipient_key,
    recipient_id,
    recipient_name,
    recipient_parent_name,
    valid_from,
    valid_to,
    valid_to is null as is_current
from versions
