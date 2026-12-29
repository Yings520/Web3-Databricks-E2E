# Demo results

## Live and historical swap reconciliation

**Status**  
Passed on December 27, 2026. All 28 swaps in the three blocks checked matched the AWS archive for December 26, 2026 (UTC).

**What worked**  
The 60-second live job received 72 candidate events and inserted 53 verified rows into `workspace.default.live_v3_swaps`.

**Blocks to compare**  
The live rows span blocks `26714268` through `26714272`. Compare blocks `26714269` through `26714271` because the first and last blocks may have been only partly captured.

### 1. Load the historical data

Run the backfill for the date of the live capture after the AWS files appear.

```bash
databricks bundle run preview_swaps --profile web3 --params archive_date=2026-12-26
```

### 2. Compare the same blocks

Run this in Databricks SQL after the backfill succeeds. It matches events by chain ID, transaction hash, and log index. It excludes live observations that were later removed from the same block.

```sql
WITH aws AS (
    SELECT *
    FROM workspace.default.historical_v3_swaps
    WHERE archive_date = DATE '2026-12-26'
      AND block_number BETWEEN 26714269 AND 26714271
),
live AS (
    SELECT l.*
    FROM workspace.default.live_v3_swaps AS l
    LEFT ANTI JOIN workspace.default.live_v3_swaps AS r
        ON r.chain_id = l.chain_id
       AND r.transaction_hash = l.transaction_hash
       AND r.log_index = l.log_index
       AND r.block_hash = l.block_hash
       AND r.removed = TRUE
    WHERE l.removed = FALSE
      AND l.block_number BETWEEN 26714269 AND 26714271
),
comparison AS (
    SELECT CASE
        WHEN l.transaction_hash IS NULL THEN 'aws_only'
        WHEN a.transaction_hash IS NULL THEN 'live_only'
        WHEN NOT (
            a.block_hash <=> l.block_hash
            AND a.amount0_raw <=> l.amount0_raw
            AND a.amount1_raw <=> l.amount1_raw
        ) THEN 'different'
        ELSE 'matched'
    END AS result
    FROM aws AS a
    FULL OUTER JOIN live AS l
        ON a.chain_id = l.chain_id
       AND a.transaction_hash = l.transaction_hash
       AND a.log_index = l.log_index
)
SELECT
    COUNT_IF(result = 'matched') AS matched,
    COUNT_IF(result = 'aws_only') AS aws_only,
    COUNT_IF(result = 'live_only') AS live_only,
    COUNT_IF(result = 'different') AS different
FROM comparison;
```

### 3. Result

| Metric | Result |
| --- | --- |
| Matched | 28 |
| AWS only | 0 |
| Live only | 0 |
| Different block hash or amounts | 0 |
