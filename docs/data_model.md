# Data model

The pipeline reads `Swap` events from verified Uniswap v3 pools on Ethereum mainnet (`chain_id = 1`). Both sources keep the transaction hash, log index, block number, block hash, and UTC block time. One transaction can contain several swaps, so the log index identifies a swap within its transaction.

## Delta tables

The job setup creates these tables in `workspace.default`. [Table definitions](../dbt/ddl/)

| Table | One row per | What it stores |
| --- | --- | --- |
| `historical_v3_swaps` | Chain, transaction hash, and log index | Decoded swap amounts and the date of the AWS archive |
| `live_v3_swaps` | Chain, transaction hash, log index, block hash, and removal flag | Live and replayed swap observations, including removal events from chain reorganizations |
| `dim_pool` | Chain and pool address | Verified pool addresses, token addresses, token decimals, and fee tiers |
| `dim_token` | Chain and token address | Token names and symbols read from Ethereum contracts |
| `live_ingestion_checkpoint` | Chain | First block covered and last finalized block processed by the collector |
| `daily_swap_reconciliation` | Archive date | Block range checked and counts of matching, AWS-only, live-only, and differing swaps |

The raw `amount0_raw` and `amount1_raw` values are signed integers stored as strings to preserve the original values from Ethereum. The analytics views divide each amount by `10` raised to the token's decimal count before calculating prices or volumes.

## dbt views

| View | Grain | What it does |
| --- | --- | --- |
| `fact_swap` | One archived swap | Joins historical swaps to the pool and token dimensions |
| `pool_metrics_1m` | One pool per UTC minute | Uses historical swaps for past UTC dates and live swaps for today. Excludes live events that were later removed from the same block. |
| `pool_metrics_1d` | One pool per UTC date | Aggregates archived swaps before the current UTC date |

Both metrics views calculate swap counts, volume for each token, and open, high, low, and close prices from executed swaps. The open and close use block number and log index to order swaps. The internal price is token0 per token1. For direct USDC pools, the dashboard converts this to USDC per token and uses the USDC side of each swap for trading volume. [Models and metric SQL](../dbt/models/marts/) · [Aggregation macro](../dbt/macros/aggregate_pool_swaps.sql)

## How the sources line up

The UTC date determines which source feeds the minute view. Today uses live data. Earlier dates appear when their AWS archive has been loaded. The dashboard displays the latest timestamp or date available from each source.

For reconciliation, the daily job compares the live and AWS rows in the same block range using chain ID, transaction hash, and log index. Matched rows must agree on block hash and both raw amounts. [Example comparison](demo_results.md)
