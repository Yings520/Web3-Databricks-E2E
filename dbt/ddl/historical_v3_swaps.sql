CREATE TABLE IF NOT EXISTS workspace.default.historical_v3_swaps (
    chain_id BIGINT,
    archive_date DATE,
    pool_address STRING,
    transaction_hash STRING,
    log_index BIGINT,
    block_number BIGINT,
    block_hash STRING,
    block_timestamp_utc TIMESTAMP,
    amount0_raw STRING,
    amount1_raw STRING
)
USING DELTA;
