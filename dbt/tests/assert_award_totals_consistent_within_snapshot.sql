{{ config(severity='warn') }}
-- Award totals should be identical on every transaction row of an award within one snapshot.
select *
from {{ ref('fct_award_snapshots') }}
where n_distinct_total_obligated > 1 or n_distinct_total_outlayed > 1
