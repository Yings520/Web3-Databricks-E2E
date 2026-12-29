{{ config(materialized='view') }}

{% set swaps %}
with live_today as (
    select *
    from {{ source('web3', 'live_v3_swaps') }}
    where floor(unix_seconds(block_timestamp_utc) / 86400)
        = floor(unix_seconds(current_timestamp()) / 86400)
),

active_live_swaps as (
    select s.*
    from live_today as s
    left anti join live_today as r
        on s.chain_id = r.chain_id
        and s.transaction_hash = r.transaction_hash
        and s.log_index = r.log_index
        and s.block_hash = r.block_hash
        and r.removed = true
    where s.removed = false
)

select
    chain_id,
    pool_address,
    archive_date as day_utc,
    date_trunc('minute', block_timestamp_utc) as minute_utc,
    block_number,
    log_index,
    token0_symbol,
    token1_symbol,
    token0_decimals,
    token1_decimals,
    amount0_raw,
    amount1_raw
from {{ ref('fact_swap') }}
where unix_date(archive_date) < floor(unix_seconds(current_timestamp()) / 86400)

union all

select
    s.chain_id,
    s.pool_address,
    date_from_unix_date(cast(floor(unix_seconds(s.block_timestamp_utc) / 86400) as int)) as day_utc,
    date_trunc('minute', s.block_timestamp_utc) as minute_utc,
    s.block_number,
    s.log_index,
    t0.token_symbol,
    t1.token_symbol,
    p.token0_decimals,
    p.token1_decimals,
    s.amount0_raw,
    s.amount1_raw
from active_live_swaps as s
left join {{ source('web3', 'dim_pool') }} as p
    on s.chain_id = p.chain_id
    and s.pool_address = p.pool_address
left join {{ source('web3', 'dim_token') }} as t0
    on p.chain_id = t0.chain_id
    and p.token0_address = t0.token_address
left join {{ source('web3', 'dim_token') }} as t1
    on p.chain_id = t1.chain_id
    and p.token1_address = t1.token_address
{% endset %}

{{ aggregate_pool_swaps(swaps, ['minute_utc', 'day_utc']) }}
