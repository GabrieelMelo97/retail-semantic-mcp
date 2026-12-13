select
    product_id,
    sku,
    product_name,
    category,
    brand,
    list_price,
    unit_cogs,
    round((list_price - unit_cogs) / nullif(list_price, 0), 4) as target_gross_margin_pct,
    updated_at
from {{ ref('stg_products') }}
