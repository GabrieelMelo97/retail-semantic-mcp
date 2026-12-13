with source as (
    select * from {{ read_raw_table('orders') }}
),

deduplicated as (
    select
        cast(order_id as varchar) as order_id,
        cast(customer_id as varchar) as customer_id,
        cast(channel_id as varchar) as channel_id,
        cast(order_date as date) as order_date,
        cast(order_timestamp as timestamp) as order_timestamp,
        lower(cast(order_status as varchar)) as order_status,
        cast(ingested_at as timestamp) as ingested_at,
        row_number() over (
            partition by order_id
            order by ingested_at desc
        ) as rn
    from source
)

select
    order_id,
    customer_id,
    channel_id,
    order_date,
    order_timestamp,
    order_status,
    ingested_at
from deduplicated
where rn = 1
