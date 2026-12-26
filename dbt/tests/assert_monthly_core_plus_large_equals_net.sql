-- Splitting out large transactions must not lose or invent dollars.
select month_start, agency_code, award_type, net_obligations,
       net_obligations_excl_large, net_large_obligations
from {{ ref('mart_monthly_obligations') }}
where abs(net_obligations - (net_obligations_excl_large + net_large_obligations)) > 0.01
