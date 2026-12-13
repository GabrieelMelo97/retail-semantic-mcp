{{
    config(
        materialized='incremental',
        unique_key=['snapshot_date', 'product_id', 'warehouse_region'],
        incremental_strategy='delete+insert',
        on_schema_change='fail',
        partition_by={
            'field': 'snapshot_date',
            'data_type': 'date',
            'granularity': 'day'
        } if target.type == 'bigquery' else none,
        cluster_by=['stockout_risk_tier', 'category'] if target.type == 'bigquery' else none,
    )
}}

with inventory_risk as (
    select * from {{ ref('int_inventory_stockout_risk') }}
    {% if is_incremental() %}
        where snapshot_date >= (
            select max(t.snapshot_date) - interval 7 day
            from {{ this }} as t
        )
    {% endif %}
)

select
    snapshot_date,
    product_id,
    sku,
    product_name,
    category,
    brand,
    warehouse_region,
    on_hand_units,
    in_transit_units,
    reorder_point_units,
    supplier_lead_time_days,
    unit_cogs,
    inventory_on_hand_value,
    avg_daily_units_14d,
    avg_net_unit_price_14d,
    days_of_inventory_on_hand,
    stockout_risk_tier,
    projected_shortfall_units,
    stockout_revenue_at_risk,
    recommended_reorder_units
from inventory_risk
