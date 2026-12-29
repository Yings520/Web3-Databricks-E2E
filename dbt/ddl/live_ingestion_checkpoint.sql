CREATE TABLE IF NOT EXISTS workspace.default.live_ingestion_checkpoint (
    chain_id BIGINT,
    first_block BIGINT,
    last_processed_block BIGINT
)
USING DELTA;
