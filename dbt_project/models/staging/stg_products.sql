with source as (
    select * from {{ read_raw_table('products') }}
)

select
    cast(product_id as varchar) as product_id,
    cast(sku as varchar) as sku,
    cast(product_name as varchar) as product_name,
    cast(category as varchar) as category,
    cast(brand as varchar) as brand,
    cast(list_price as double) as list_price,
    cast(unit_cogs as double) as unit_cogs,
    cast(updated_at as timestamp) as updated_at
from source
