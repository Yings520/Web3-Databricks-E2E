{{config(materialized='view')}}

with swaps as (
    select *
    from {{ source('web3', 'historical_v3_swaps') }}
),

pools as (
    select *
    from {{ source('web3', 'dim_pool') }}
),

tokens as (
    select *
    from {{ source('web3', 'dim_token') }}
)


select
    s.chain_id,
    s.transaction_hash,
    s.log_index,
    s.archive_date,
    s.block_number,
    s.block_hash,
    s.block_timestamp_utc,
    s.pool_address,
    p.fee as pool_fee,
    p.token0_address,
    t0.token_name as token0_name,
    t0.token_symbol as token0_symbol,
    p.token0_decimals,
    s.amount0_raw,
    p.token1_address,
    t1.token_name as token1_name,
    t1.token_symbol as token1_symbol,
    p.token1_decimals,
    s.amount1_raw
from swaps as s
left join pools as p
    on s.chain_id = p.chain_id
    and s.pool_address = p.pool_address
left join tokens as t0
    on p.chain_id = t0.chain_id
    and p.token0_address = t0.token_address
left join tokens as t1
    on p.chain_id = t1.chain_id
    and p.token1_address = t1.token_address
