-- Singular financial reconciliation test:
-- Daily aggregated mart net_revenue must reconcile exactly with line-item fact table.
with fact_total as (
    select round(sum(net_revenue), 2) as total_net_revenue
    from {{ ref('fct_order_items') }}
),

mart_total as (
    select round(sum(net_revenue), 2) as total_net_revenue
    from {{ ref('mart_channel_margin_daily') }}
)

select
    f.total_net_revenue as fact_net_revenue,
    m.total_net_revenue as mart_net_revenue
from fact_total as f
cross join mart_total as m
where abs(f.total_net_revenue - m.total_net_revenue) > 0.05
