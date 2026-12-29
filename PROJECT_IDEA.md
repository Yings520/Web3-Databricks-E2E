# Web3 Price and Trading Activity Pipeline

## Main idea

Build an end-to-end data pipeline in Databricks to learn how Web3 trades are recorded and how to turn them into a dashboard. Start with WETH/USDC swaps from one Uniswap v3 pool on Ethereum. A swap is a trade where someone exchanges one token for another.

Use batch processing to load past trades and streaming to collect new trades as they happen. Bring both into one Delta table and count each swap once. Start with a short time window, then add more tokens, using one active USDC pool per token. Use 100,000 consecutive Ethereum blocks later as a batch performance benchmark.

## Data sources

- **Batch** — Use the free AWS Public Blockchain Data Ethereum logs at `s3://aws-public-blockchain/v1.0/eth/logs/`. The files are stored as Parquet by date. Select the `Swap` events from the pool you are tracking. [AWS Open Data Registry](https://registry.opendata.aws/aws-public-blockchain/) · [File layout and schema](https://github.com/aws-solutions-library-samples/guidance-for-digital-assets-on-aws/tree/main/analytics)
- **Streaming** — Subscribe to the same pool’s `Swap` events through PublicNode’s free, rate-limited Ethereum WebSocket at `wss://ethereum-rpc.publicnode.com`. [PublicNode Ethereum](https://ethereum.publicnode.com/)
- **First pool** — Use the Uniswap v3 WETH/USDC pool at `0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640`. Quote the trade price in USDC per WETH. [Uniswap pool example](https://blog.uniswap.org/uniswap-v3-math-primer)

## Analytical objectives

| Business question | Dashboard metric or chart |
| --- | --- |
| What was the latest trade price for the selected token? | Show the latest observed price in USDC and the trade time in UTC. |
| How has the price changed? | Show a price chart for the last hour and display the 1-hour, 24-hour, and 7-day percentage changes. |
| Which tokens moved the most over the same period? | Compare percentage price changes across tokens. Start every series at 0% at the same time. |
| How actively is each token traded? | Show total swap count, total trade volume in USDC, and buy and sell counts for the selected period. A swap that buys WETH with USDC counts as a WETH buy. |

Show the price and trading activity charts on the same time axis so you can see whether trading picked up when the price moved. The dashboard measures the Uniswap pools we track.
