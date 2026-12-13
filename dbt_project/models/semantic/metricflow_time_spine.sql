{{
    config(
        materialized='table',
        schema='marts',
    )
}}

with date_spine as (
    select
        cast(range_date as date) as date_day
    from range(date '2025-01-01', date '2027-01-01', interval 1 day) as t(range_date)
)

select date_day
from date_spine
