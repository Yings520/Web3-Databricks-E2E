"""Print a row-filtered dataset query for the existing dashboard."""

import json
from argparse import ArgumentParser
from pathlib import Path
from typing import TypedDict, cast

TOKEN_DATASETS = {"comparison", "token_options", "live_tape", "token_prices"}
STATIC_DATASETS = {"grain_options"}
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"


class Dataset(TypedDict):
    name: str
    queryLines: list[str]


class Dashboard(TypedDict):
    datasets: list[Dataset]


def restrict_dashboard(dashboard: Dashboard) -> Dashboard:
    names = {dataset["name"] for dataset in dashboard["datasets"]}
    if names != TOKEN_DATASETS | STATIC_DATASETS | {"source_status"}:
        raise ValueError("Review row filters for the changed set of dashboard datasets.")

    for dataset in dashboard["datasets"]:
        if dataset["name"] in TOKEN_DATASETS:
            query = "".join(dataset["queryLines"])
            pool_filter = "from workspace.default.dim_pool\n    where chain_id = 1\n"
            if query.count(pool_filter) != 1:
                raise ValueError(f"Review the pool query in {dataset['name']}.")
            query = query.replace(
                pool_filter,
                pool_filter + "      and __aibi_external_value in (token0_address, token1_address)\n",
            )
        elif dataset["name"] == "source_status":
            query = restrict_coverage("".join(dataset["queryLines"]))
        else:
            continue
        dataset["queryLines"] = query.splitlines(keepends=True)
    return dashboard


def restrict_coverage(query: str) -> str:
    allowed_pools = f"""with allowed_pools as (
    select chain_id, pool_address
    from workspace.default.dim_pool
    where chain_id = 1
      and '{USDC}' in (token0_address, token1_address)
      and __aibi_external_value in (token0_address, token1_address)
),
hours as ("""
    if not query.startswith("with hours as ("):
        raise ValueError("Review the source coverage query.")
    query = query.replace("with hours as (", allowed_pools, 1)
    for table in ("pool_metrics_1d", "pool_metrics_1m"):
        reference = f"from workspace.default.{table}"
        if query.count(reference) != 1:
            raise ValueError(f"Review the coverage query for {table}.")
        query = query.replace(reference, reference + "\n    inner join allowed_pools using (chain_id, pool_address)")
    return query


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    _ = parser.add_argument("source", type=Path)
    _ = parser.add_argument("dataset", choices=sorted(TOKEN_DATASETS | {"source_status"}))
    args = parser.parse_args()
    source = cast(Path, args.source)
    dataset_name = cast(str, args.dataset)
    dashboard = restrict_dashboard(cast(Dashboard, json.loads(source.read_text(encoding="utf-8"))))
    dataset = next(dataset for dataset in dashboard["datasets"] if dataset["name"] == dataset_name)
    print("".join(dataset["queryLines"]).rstrip())
