{% snapshot snap_product_costs %}

{{
    config(
      target_schema='snapshots',
      unique_key='product_id',
      strategy='check',
      check_cols=['list_price', 'unit_cogs']
    )
}}

select
    product_id,
    sku,
    product_name,
    category,
    brand,
    list_price,
    unit_cogs,
    updated_at
from {{ ref('stg_products') }}

{% endsnapshot %}
