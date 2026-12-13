with source as (
    select * from {{ read_raw_table('channels') }}
)

select
    cast(channel_id as varchar) as channel_id,
    cast(channel_name as varchar) as channel_name,
    cast(channel_type as varchar) as channel_type,
    cast(region as varchar) as region,
    cast(commission_rate as double) as commission_rate
from source
