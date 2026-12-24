-- Every recipient must have exactly one current version, and versions must not overlap.
select recipient_id, count(*) as current_versions
from {{ ref('dim_recipient') }}
where is_current
group by recipient_id
having count(*) <> 1

union all

select a.recipient_id, 0 as current_versions
from {{ ref('dim_recipient') }} a
join {{ ref('dim_recipient') }} b
  on a.recipient_id = b.recipient_id
 and a.recipient_key <> b.recipient_key
 and a.valid_from < coalesce(b.valid_to, date '9999-12-31')
 and b.valid_from < coalesce(a.valid_to, date '9999-12-31')
