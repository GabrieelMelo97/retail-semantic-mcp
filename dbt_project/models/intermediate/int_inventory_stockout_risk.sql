with inventory as (
    select * from {{ ref('stg_daily_inventory') }}
),

products as (
    select * from {{ ref('stg_products') }}
),

max_sales_date as (
    select max(order_date) as latest_date
    from {{ ref('stg_orders') }}
),

velocity_14d as (
    select
        e.product_id,
        round(sum(e.quantity) / 14.0, 4) as avg_daily_units_14d,
        round(
            case
                when sum(e.quantity) > 0 then sum(e.net_revenue) / sum(e.quantity)
                else 0.0
            end,
            2
        ) as avg_net_unit_price_14d
    from {{ ref('int_order_item_economics') }} as e
    cross join max_sales_date as m
    where
        e.is_completed = 1
        and e.order_date > m.latest_date - interval 14 day
    group by e.product_id
)

select
    i.snapshot_date,
    i.product_id,
    p.sku,
    p.product_name,
    p.category,
    p.brand,
    i.warehouse_region,
    i.on_hand_units,
    i.in_transit_units,
    i.reorder_point_units,
    i.supplier_lead_time_days,
    i.unit_cogs,
    round(i.on_hand_units * i.unit_cogs, 2) as inventory_on_hand_value,
    coalesce(v.avg_daily_units_14d, 0.0) as avg_daily_units_14d,
    coalesce(v.avg_net_unit_price_14d, p.list_price) as avg_net_unit_price_14d,
    case
        when coalesce(v.avg_daily_units_14d, 0.0) > 0
            then
                round(i.on_hand_units / v.avg_daily_units_14d, 1)
        else 999.0
    end as days_of_inventory_on_hand,
    case
        when coalesce(v.avg_daily_units_14d, 0.0) <= 0 then 'healthy'
        when (i.on_hand_units / v.avg_daily_units_14d) < i.supplier_lead_time_days * 0.5 then 'critical'
        when (i.on_hand_units / v.avg_daily_units_14d) < i.supplier_lead_time_days then 'warning'
        else 'healthy'
    end as stockout_risk_tier,
    round(
        greatest(
            0.0,
            (coalesce(v.avg_daily_units_14d, 0.0) * i.supplier_lead_time_days)
            - (i.on_hand_units + i.in_transit_units)
        ),
        1
    ) as projected_shortfall_units,
    round(
        greatest(
            0.0,
            (coalesce(v.avg_daily_units_14d, 0.0) * i.supplier_lead_time_days)
            - (i.on_hand_units + i.in_transit_units)
        ) * coalesce(v.avg_net_unit_price_14d, p.list_price),
        2
    ) as stockout_revenue_at_risk,
    cast(
        ceil(
            greatest(
                0.0,
                (coalesce(v.avg_daily_units_14d, 0.0) * (i.supplier_lead_time_days + 14))
                - (i.on_hand_units + i.in_transit_units)
            )
        ) as integer
    ) as recommended_reorder_units
from inventory as i
inner join products as p
    on i.product_id = p.product_id
left join velocity_14d as v
    on i.product_id = v.product_id
