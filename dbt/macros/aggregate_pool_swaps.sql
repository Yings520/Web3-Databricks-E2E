{% macro aggregate_pool_swaps(swap_query, time_columns) %}
with swaps as (
    {{ swap_query }}
),

amounts as (
    select
        *,
        try_cast(amount0_raw as double) / power(10, token0_decimals) as amount0,
        try_cast(amount1_raw as double) / power(10, token1_decimals) as amount1
    from swaps
),

priced_swaps as (
    select
        *,
        try_divide(nullif(abs(amount0), 0), abs(amount1)) as price,
        struct(block_number, log_index) as event_order
    from amounts
)

select
    chain_id,
    pool_address,
    {{ time_columns | join(', ') }},
    max(token0_symbol) as token0_symbol,
    max(token1_symbol) as token1_symbol,
    count(*) as swap_count,
    sum(abs(amount0)) as volume_token0,
    sum(abs(amount1)) as volume_token1,
    min_by(price, event_order) filter (where price is not null) as open_price,
    max(price) as high_price,
    min(price) as low_price,
    max_by(price, event_order) filter (where price is not null) as close_price
from priced_swaps
group by chain_id, pool_address, {{ time_columns | join(', ') }}
{% endmacro %}
