{{ config(severity='warn') }}
-- Warns when a Full file loses more than max_full_removed_share of its rows between snapshots.
-- (Delta files are excluded: their membership is known to churn.)
select *
from {{ ref('snapshot_row_churn') }}
where file_kind = 'full'
  and removed_share > {{ var('max_full_removed_share') }}
