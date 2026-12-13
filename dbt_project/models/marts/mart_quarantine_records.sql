with raw_returns as (
    select * from {{ read_raw_table('returns') }}
),

valid_order_items as (
    select order_item_id from {{ ref('stg_order_items') }}
),

bad_returns as (
    select
        'raw_retail.returns' as source_table,
        cast(r.return_id as varchar) as record_id,
        case
            when cast(r.refund_amount as double) < 0.0 then 'negative_refund_amount'
            when cast(r.returned_quantity as integer) <= 0 then 'non_positive_returned_quantity'
            when oi.order_item_id is null then 'orphan_order_item_id'
        end as rejection_reason,
        cast(r.return_date as date) as event_date,
        cast(r.refund_amount as double) as numeric_value,
        current_timestamp as detected_at
    from raw_returns as r
    left join valid_order_items as oi
        on cast(r.order_item_id as varchar) = oi.order_item_id
    where
        cast(r.refund_amount as double) < 0.0
        or cast(r.returned_quantity as integer) <= 0
        or oi.order_item_id is null
),

raw_inventory as (
    select * from {{ read_raw_table('daily_inventory') }}
),

bad_inventory as (
    select
        'raw_retail.daily_inventory' as source_table,
        concat(
            cast(i.snapshot_date as varchar),
            '-',
            cast(i.product_id as varchar),
            '-',
            cast(i.warehouse_region as varchar)
        ) as record_id,
        case
            when cast(i.on_hand_units as integer) < 0 then 'negative_on_hand_units'
            when cast(i.in_transit_units as integer) < 0 then 'negative_in_transit_units'
            when cast(i.unit_cogs as double) <= 0 then 'non_positive_unit_cogs'
        end as rejection_reason,
        cast(i.snapshot_date as date) as event_date,
        cast(i.on_hand_units as double) as numeric_value,
        current_timestamp as detected_at
    from raw_inventory as i
    where
        cast(i.on_hand_units as integer) < 0
        or cast(i.in_transit_units as integer) < 0
        or cast(i.unit_cogs as double) <= 0
)

select
    source_table,
    record_id,
    rejection_reason,
    event_date,
    numeric_value,
    cast(detected_at as timestamp) as detected_at
from bad_returns

union all

select
    source_table,
    record_id,
    rejection_reason,
    event_date,
    numeric_value,
    cast(detected_at as timestamp) as detected_at
from bad_inventory
