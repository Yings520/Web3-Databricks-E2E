CREATE TABLE IF NOT EXISTS workspace.default.dim_pool (
    chain_id BIGINT,
    pool_address STRING,
    token0_address STRING,
    token1_address STRING,
    fee INT,
    token0_decimals INT,
    token1_decimals INT
)
USING DELTA;
