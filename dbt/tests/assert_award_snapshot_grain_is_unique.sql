select award_key, snapshot_date, count(*) as n
from {{ ref('fct_award_snapshots') }}
group by 1, 2
having count(*) > 1
