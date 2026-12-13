select
    channel_id,
    channel_name,
    channel_type,
    region,
    commission_rate
from {{ ref('stg_channels') }}
