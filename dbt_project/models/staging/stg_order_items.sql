with source as (
    select * from {{ read_raw_table('order_items') }}
)

select
    cast(order_item_id as varchar) as order_item_id,
    cast(order_id as varchar) as order_id,
    cast(product_id as varchar) as product_id,
    cast(quantity as integer) as quantity,
    cast(unit_list_price as double) as unit_list_price,
    cast(discount_amount as double) as discount_amount,
    cast(shipping_subsidy as double) as shipping_subsidy,
    cast(unit_cogs as double) as unit_cogs
from source
