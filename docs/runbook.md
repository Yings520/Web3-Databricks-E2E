# Run the pipeline

You need Python 3.12, `uv`, the Databricks CLI, and a Databricks workspace with serverless jobs and a SQL warehouse. The jobs need permission to create and write Delta tables in `workspace.default`. dbt needs to create views in the same schema, and the dashboard needs to read them. The jobs also need network access to AWS Public Blockchain Data and PublicNode.

Run these commands from the repository root.

## 1. Build and deploy the jobs

Replace the example workspace URL with your own. The job definitions install the Python wheel from `dist/`.

```bash
databricks auth login --host https://your-workspace.cloud.databricks.com --profile web3
uv build --wheel --python 3.12
databricks bundle validate --profile web3
databricks bundle deploy --profile web3
```

The bundle uses the `dev` target by default. Each job runs the SQL in `dbt/ddl/` before its ingestion task.

## 2. Load historical and live swaps

Choose a UTC date whose AWS archive is available. This example uses the date from the [recorded demo](demo_results.md).

```bash
databricks bundle run preview_swaps --profile web3 --params archive_date=2026-12-26
databricks bundle run load_tokens --profile web3
databricks bundle run live_swaps --profile web3
```

Run the historical job first so it can populate the pool catalog before `load_tokens` fetches the names and symbols. `live_swaps` catches up through the latest finalized block and then listens for new events for 60 seconds. Its first run starts up to ten finalized blocks back. Check that it has initialized the checkpoint before running `daily_ingestion`.

## 3. Build the dbt views

Set up `~/.dbt/profiles.yml` with a profile named `web3_analytics`. Use your workspace hostname without `https://` and the HTTP path from your SQL warehouse connection details.

```yaml
web3_analytics:
  target: dev
  outputs:
    dev:
      type: databricks
      host: your-workspace.cloud.databricks.com
      http_path: /sql/1.0/warehouses/your-warehouse-id
      catalog: workspace
      schema: default
      auth_type: oauth
      threads: 1
```

Use `uvx` to run dbt with the Databricks adapter.

```bash
uvx --python 3.12 --from dbt-core --with dbt-databricks dbt debug --project-dir dbt
uvx --python 3.12 --from dbt-core --with dbt-databricks dbt build --project-dir dbt
```

## 4. Open the dashboard

Import [`uniswap_token_comparison.lvdash.json`](../dashboards/uniswap_token_comparison.lvdash.json) under **Dashboards** in Databricks and select your SQL warehouse. Set the date filter to include the archive date you loaded. Select tokens with available swaps and choose a time grain such as **Hour** or **Day**.

The **Data coverage** panel shows the latest loaded archive date and the latest minute with live data today. The optional web app has its own [setup guide](../embedding/README.md).

## Scheduled ingestion

The job definitions specify a five-minute interval for `live_swaps` and a 02:00 UTC schedule for `daily_ingestion`. Check the schedule status in your Databricks workspace after deployment.

In automatic mode, `daily_ingestion` works forward from `start_date` and resumes after the last reconciled archive date. For each available day through yesterday UTC, it loads archive swaps and token metadata, compares the archive with the collector's block range, and saves the counts. It waits for the next run if the day's archive has yet to arrive.

After deploying and running the live collector, you can start automatic ingestion manually with a date that fits your capture window.

```bash
databricks bundle run daily_ingestion --profile web3 --params start_date=YYYY-MM-DD
```

To check a specific set of blocks, first load the archive day with `preview_swaps`. Then use the explicit date and block parameters. This mode prints the comparison counts.

```bash
databricks bundle run daily_ingestion --profile web3 \
  --params archive_date=2026-12-26,first_block=26714269,last_block=26714271
```

The block numbers above come from the recorded demo. Use blocks covered by your own collector when you run it in a new workspace.
