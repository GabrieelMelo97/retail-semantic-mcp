-- Singular business rule test: Net Revenue must never exceed GMV for any order item.
select
    order_item_id,
    gross_merchandise_value,
    net_revenue
from {{ ref('fct_order_items') }}
where net_revenue > gross_merchandise_value + 0.01
