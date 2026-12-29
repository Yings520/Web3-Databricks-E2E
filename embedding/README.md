# Embed Uniswap Token Comparison

This Flask and Vite template points to the existing published Databricks dashboard. GitHub sign-in identifies the viewer. The server maps that account to WETH or WBTC and passes the assigned token address to Databricks as `external_value`. Dataset SQL uses `__aibi_external_value` to enforce row-level access. [Databricks external embedding guide](https://docs.databricks.com/aws/en/dashboards/share/embedding/external-embed)

## Configure the existing dashboard

The current published dashboard still uses its original datasets. Review the SQL changes in its draft before republishing. From the project root, print the replacement SQL for `comparison`, `token_options`, `source_status`, `live_tape`, and `token_prices` one at a time. `grain_options` contains only fixed time-grain choices.

```bash
python3 embedding/prepare_dashboard.py \
  dashboards/uniswap_token_comparison.lvdash.json comparison
```

Apply each query to its matching dataset in the existing dashboard. These queries require a viewer scope. Check how the native Databricks view behaves before replacing the published version. The command only prints SQL.

Use an existing Databricks service principal with access to the dashboard and its data. Add the app's HTTPS origin to the workspace's approved embedding domains. [Embedding settings](https://docs.databricks.com/aws/en/ai-bi/admin/embed)

## Run the app

Use Python 3.12, `uv`, and Node.js 24. Set the GitHub OAuth app callback to `http://localhost:8080/auth/callback` for local testing or `<public-origin>/auth/callback` for the deployed app.

```bash
cd embedding
cp .env.example .env
npm ci
npm run build
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
uv run --no-project --env-file .env .venv/bin/gunicorn --bind 127.0.0.1:8080 'app:create_app()'
```

Fill in `.env` before starting Gunicorn. Set the GitHub OAuth credentials, Databricks service principal credentials, and a random Flask secret. Keep secrets in the app environment. The dashboard ID is already set in the template. After the Databricks dataset filters are published, set `VIEWER_SCOPES` to a JSON object mapping the approved numeric GitHub user IDs to `WETH` or `WBTC`, for example `{"123456":"WETH","789012":"WBTC"}`. It starts empty. [.env.example](.env.example)

Use two approved accounts to verify that the token picker, price charts, coverage, and live swaps follow each account's assigned token. Test a third account without an assignment and confirm it cannot open the embedded dashboard.

## Link from GitHub

Deploy this directory to an HTTPS host that can run the Flask server. Use `Dockerfile` if the host deploys containers. Set `PUBLIC_ORIGIN` to the app's public origin. Add the app URL to the GitHub README so visitors can open the demo. GitHub serves the link, and the app handles OAuth and renders the dashboard. [GitHub Pages hosting](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages)
