CREATE TABLE IF NOT EXISTS workspace.default.daily_swap_reconciliation (
    archive_date DATE,
    first_block BIGINT,
    last_block BIGINT,
    matched BIGINT,
    aws_only BIGINT,
    live_only BIGINT,
    different BIGINT
)
USING DELTA;
