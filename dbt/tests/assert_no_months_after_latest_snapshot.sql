{{ config(severity='warn') }}
-- Transactions dated after the snapshot month would be future-dated records.
select month_start, agency_code, award_type, n_transactions
from {{ ref('mart_monthly_obligations') }}
where months_before_snapshot < 0 and n_transactions > 0
