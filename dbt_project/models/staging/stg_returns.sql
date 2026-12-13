with source as (
    select * from {{ read_raw_table('returns') }}
)

select
    cast(return_id as varchar) as return_id,
    cast(order_item_id as varchar) as order_item_id,
    cast(order_id as varchar) as order_id,
    cast(return_date as date) as return_date,
    cast(returned_quantity as integer) as returned_quantity,
    cast(refund_amount as double) as refund_amount,
    cast(return_reason as varchar) as return_reason
from source
