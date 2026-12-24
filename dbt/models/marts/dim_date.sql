-- One row per calendar day across the fiscal years we cover. The federal fiscal year starts Oct 1.
with days as (
    select cast(d as date) as date_day
    from generate_series(date '2012-10-01', date '2028-09-30', interval 1 day) as t(d)
)

select
    date_day,
    year(date_day)                                            as calendar_year,
    month(date_day)                                           as calendar_month,
    strftime(date_day, '%Y-%m')                               as year_month,
    case when month(date_day) >= 10 then year(date_day) + 1
         else year(date_day) end                              as fiscal_year,
    case when month(date_day) in (10, 11, 12) then 1
         when month(date_day) in (1, 2, 3) then 2
         when month(date_day) in (4, 5, 6) then 3
         else 4 end                                           as fiscal_quarter,
    ((month(date_day) + 2) % 12) + 1                          as fiscal_month,
    dayofweek(date_day) in (0, 6)                             as is_weekend
from days
