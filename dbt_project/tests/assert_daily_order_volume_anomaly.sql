-- Singular data quality test: detect abrupt daily order volume drops
-- (possible silent ingestion outage or upstream API truncation).
with daily_orders as (
    select
        order_date,
        count(distinct order_id) as order_count
    from {{ ref('stg_orders') }}
    group by order_date
),

stats as (
    select
        avg(order_count) as mean_orders,
        stddev_samp(order_count) as std_orders
    from daily_orders
)

select
    d.order_date,
    d.order_count,
    round(s.mean_orders, 2) as mean_orders,
    round(s.std_orders, 2) as std_orders
from daily_orders as d
cross join stats as s
where
    d.order_count < 5
    or (
        s.std_orders > 0
        and ((d.order_count - s.mean_orders) / s.std_orders) < -3.5
    )
