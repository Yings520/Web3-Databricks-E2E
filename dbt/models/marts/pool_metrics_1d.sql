{{ config(materialized='view') }}

{% set swaps %}
select
    chain_id,
    pool_address,
    archive_date as day_utc,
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
{% endset %}

{{ aggregate_pool_swaps(swaps, ['day_utc']) }}
