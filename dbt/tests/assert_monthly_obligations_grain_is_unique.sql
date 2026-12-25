select month_start, agency_code, award_type, count(*) as n
from {{ ref('mart_monthly_obligations') }}
group by 1, 2, 3
having count(*) > 1
