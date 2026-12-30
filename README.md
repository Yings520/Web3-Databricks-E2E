# Web3 Swap Analytics on Databricks

I built an end-to-end data pipeline in Databricks for Uniswap v3 trades on Ethereum. It decodes raw swap logs, loads historical and live trades into Delta Lake, and checks for differences when both sources cover the same blocks.

The dashboard shows prices, trading volume, and swap counts for WETH/USDC and other pairs that trade directly against USDC.

## How it works

![AWS historical archives and live Ethereum swaps feed the Databricks AI/BI dashboard through Delta Lake](docs/showcase/ingestion-pipeline.png)

1. **Load historical trades.** Python and Polars read daily Ethereum logs from AWS Public Blockchain Data. The pipeline checks pool addresses against the Uniswap v3 factory, decodes the swap amounts, and writes verified swaps to Delta Lake.
2. **Collect recent trades.** A Databricks job catches up on finalized blocks using PublicNode's Ethereum RPC, then listens for new swap events over a WebSocket. The daily archive job compares the two sources over the block range covered by the collector.
3. **Build the dashboard.** dbt creates minute and daily views. The dashboard uses archived swaps for earlier UTC dates and live swaps for the current UTC day.

## What the dashboard shows

- Price changes from a shared 0% starting point so you can compare tokens in the same date range.
- Price candles, USDC volume, swap counts, and the last observed price for each token in the selected range.
- The latest live swaps and how recent the historical and live data are.

For the price comparison, the dashboard chooses the direct USDC pool with the most USDC volume for each token in the selected range.

## Demo result

In one reconciliation check, all **28 swaps across three Ethereum blocks** matched the AWS archive. The two sources agreed on each swap's block hash and both token amounts. [Demo query and results](docs/demo_results.md)

## Run the project

1. Build the Python wheel and deploy the jobs to a Databricks workspace.
2. Load a day of historical swaps and its token metadata, then run the live collector.
3. Build the dbt views and import the AI/BI dashboard.

The [setup and run guide](docs/runbook.md) walks through each step.

## Dashboard demo

![Uniswap Token Comparison dashboard showing data coverage, price performance, price candles, volume, and live swaps](docs/showcase/dashboard-overview.png)

![Databricks demo comparing WETH and WBTC, changing the UTC date range and time grain, and reviewing the charts and live swaps](docs/showcase/uniswap-dashboard-hd.gif)

Open the existing published dashboard with your Databricks account. [Uniswap Token Comparison](https://dbc-0517d118-6fcb.cloud.databricks.com/dashboardsv3/01f201ea76b31fce9ace555a6f64480b/published?o=7474653853632531)

The optional embedding template targets the same dashboard and uses GitHub sign-in. See the setup guide for the hosting and dataset changes needed to enable row-level access. [Dashboard embed setup](embedding/README.md)

## Explore the code

| Path | What you'll find |
| --- | --- |
| [`src/web3_pipeline/`](src/web3_pipeline/) | Python jobs for historical swaps, live swaps, pool and token metadata, and reconciliation |
| [`resources/`](resources/) | Databricks job definitions and schedules |
| [`dbt/`](dbt/) | Delta table definitions and analytics views. [Data model](docs/data_model.md) |
| [`dashboards/`](dashboards/) | Databricks AI/BI dashboard export |
| [`embedding/`](embedding/) | Flask and Vite app for embedding the dashboard |
