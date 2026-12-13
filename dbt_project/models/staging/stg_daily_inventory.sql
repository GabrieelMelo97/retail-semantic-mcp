with source as (
    select * from {{ read_raw_table('daily_inventory') }}
)

select
    cast(snapshot_date as date) as snapshot_date,
    cast(product_id as varchar) as product_id,
    cast(warehouse_region as varchar) as warehouse_region,
    cast(on_hand_units as integer) as on_hand_units,
    cast(in_transit_units as integer) as in_transit_units,
    cast(reorder_point_units as integer) as reorder_point_units,
    cast(supplier_lead_time_days as integer) as supplier_lead_time_days,
    cast(unit_cogs as double) as unit_cogs
from source
where
    cast(on_hand_units as integer) >= 0
    and cast(in_transit_units as integer) >= 0
    and cast(unit_cogs as double) > 0
