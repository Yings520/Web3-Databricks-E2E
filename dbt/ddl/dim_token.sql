CREATE TABLE IF NOT EXISTS workspace.default.dim_token (
    chain_id BIGINT,
    token_address STRING,
    token_name STRING,
    token_symbol STRING
)
USING DELTA;
