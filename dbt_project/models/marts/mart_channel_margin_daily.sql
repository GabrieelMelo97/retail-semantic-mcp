select
    order_date,
    channel_name,
    channel_type,
    region,
    category,
    cast(count(distinct order_id) as bigint) as total_orders,
    cast(count(distinct case when is_completed = 1 then order_id end) as bigint) as completed_orders,
    cast(sum(quantity) as bigint) as gross_units_sold,
    cast(sum(returned_quantity) as bigint) as returned_units,
    round(sum(gross_merchandise_value), 2) as gmv,
    round(sum(discount_amount), 2) as discount_amount,
    round(sum(refund_amount), 2) as refund_amount,
    round(sum(net_revenue), 2) as net_revenue,
    round(sum(total_cogs), 2) as total_cogs,
    round(sum(channel_commission), 2) as channel_commission,
    round(sum(shipping_subsidy), 2) as shipping_subsidy,
    round(sum(gross_profit), 2) as gross_profit,
    round(sum(contribution_margin), 2) as contribution_margin
from {{ ref('fct_order_items') }}
group by
    order_date,
    channel_name,
    channel_type,
    region,
    category
