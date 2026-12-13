with order_items as (
    select * from {{ ref('stg_order_items') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

channels as (
    select * from {{ ref('stg_channels') }}
),

products as (
    select * from {{ ref('stg_products') }}
),

returns_by_item as (
    select
        order_item_id,
        sum(returned_quantity) as returned_quantity,
        sum(refund_amount) as refund_amount,
        max(return_reason) as primary_return_reason
    from {{ ref('stg_returns') }}
    group by order_item_id
),

joined as (
    select
        oi.order_item_id,
        oi.order_id,
        o.customer_id,
        o.order_date,
        o.order_status,
        c.channel_id,
        c.channel_name,
        c.channel_type,
        c.region,
        c.commission_rate,
        p.product_id,
        p.sku,
        p.product_name,
        p.category,
        p.brand,
        oi.quantity,
        cast(coalesce(r.returned_quantity, 0) as integer) as returned_quantity,
        r.primary_return_reason,
        oi.unit_list_price,
        oi.unit_cogs,
        round(oi.quantity * oi.unit_list_price, 2) as gross_merchandise_value,
        case
            when o.order_status = 'completed' then oi.discount_amount
            else 0.0
        end as discount_amount,
        case
            when o.order_status = 'completed' then coalesce(r.refund_amount, 0.0)
            else 0.0
        end as refund_amount,
        case
            when o.order_status = 'completed' then oi.shipping_subsidy
            else 0.0
        end as shipping_subsidy,
        case
            when o.order_status = 'completed' then 1
            else 0
        end as is_completed,
        case
            when coalesce(r.returned_quantity, 0) > 0 then 1
            else 0
        end as is_returned
    from order_items as oi
    inner join orders as o
        on oi.order_id = o.order_id
    inner join channels as c
        on o.channel_id = c.channel_id
    inner join products as p
        on oi.product_id = p.product_id
    left join returns_by_item as r
        on oi.order_item_id = r.order_item_id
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
    case
        when is_completed = 1
            then
                round(
                    greatest(
                        0.0,
                        gross_merchandise_value - discount_amount - refund_amount
                    ),
                    2
                )
        else 0.0
    end as net_revenue,
    case
        when is_completed = 1
            then
                round((quantity - returned_quantity) * unit_cogs, 2)
        else 0.0
    end as total_cogs,
    case
        when is_completed = 1
            then
                round(
                    greatest(
                        0.0,
                        gross_merchandise_value - discount_amount - refund_amount
                    ) * commission_rate,
                    2
                )
        else 0.0
    end as channel_commission,
    shipping_subsidy,
    case
        when is_completed = 1
            then
                round(
                    greatest(
                        0.0,
                        gross_merchandise_value - discount_amount - refund_amount
                    ) - ((quantity - returned_quantity) * unit_cogs),
                    2
                )
        else 0.0
    end as gross_profit,
    case
        when is_completed = 1
            then
                round(
                    greatest(
                        0.0,
                        gross_merchandise_value - discount_amount - refund_amount
                    )
                    - ((quantity - returned_quantity) * unit_cogs)
                    - (
                        greatest(
                            0.0,
                            gross_merchandise_value - discount_amount - refund_amount
                        ) * commission_rate
                    )
                    - shipping_subsidy,
                    2
                )
        else 0.0
    end as contribution_margin
from joined
