{{
    config(
        materialized='incremental',
        unique_key='order_item_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail',
        partition_by={
            'field': 'order_date',
            'data_type': 'date',
            'granularity': 'day'
        } if target.type == 'bigquery' else none,
        cluster_by=['channel_name', 'category'] if target.type == 'bigquery' else none,
    )
}}

with economics as (
    select * from {{ ref('int_order_item_economics') }}
    {% if is_incremental() %}
        where order_date >= (
            select max(t.order_date) - interval {{ var('incremental_lookback_days') }} day
            from {{ this }} as t
        )
    {% endif %}
)

select
    order_item_id,
    order_id,
    customer_id,
    order_date,
    order_status,
    channel_id,
    channel_name,
    channel_type,
    region,
    product_id,
    sku,
    product_name,
    category,
    brand,
    quantity,
    returned_quantity,
    primary_return_reason,
    is_completed,
    is_returned,
    gross_merchandise_value,
    discount_amount,
    refund_amount,
    net_revenue,
    total_cogs,
    channel_commission,
    shipping_subsidy,
    gross_profit,
    contribution_margin
from economics
