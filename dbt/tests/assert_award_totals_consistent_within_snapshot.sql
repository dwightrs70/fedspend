{{ config(severity='warn') }}
-- Assistance award totals were identical on every row of an award within a snapshot (0 exceptions
-- in the 2026-11-06 and 2026-12-06 snapshots), so a conflict there means the source changed.
-- Contracts are excluded on purpose: their totals legitimately differ by row (see
-- models/marts/fct_award_snapshots.sql).
select *
from {{ ref('fct_award_snapshots') }}
where award_type = 'assistance'
  and (n_distinct_total_obligated > 1 or n_distinct_total_outlayed > 1)
