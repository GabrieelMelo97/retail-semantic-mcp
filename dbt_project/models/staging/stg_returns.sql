with source as (
    select * from {{ read_raw_table('returns') }}
),

valid_order_items as (
    select order_item_id from {{ ref('stg_order_items') }}
)

select
    cast(r.return_id as varchar) as return_id,
    cast(r.order_item_id as varchar) as order_item_id,
    cast(r.order_id as varchar) as order_id,
    cast(r.return_date as date) as return_date,
    cast(r.returned_quantity as integer) as returned_quantity,
    cast(r.refund_amount as double) as refund_amount,
    cast(r.return_reason as varchar) as return_reason
from source as r
inner join valid_order_items as oi
    on cast(r.order_item_id as varchar) = oi.order_item_id
where
    cast(r.refund_amount as double) >= 0.0
    and cast(r.returned_quantity as integer) > 0
