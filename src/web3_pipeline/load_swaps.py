from argparse import ArgumentParser
from datetime import date
from typing import cast

import polars as pl
from databricks.connect import DatabricksSession
from pyspark.sql import DataFrame, SparkSession

from web3_pipeline.historical import scan_swap_candidates
from web3_pipeline.pool_catalog import discover_pools

DIM_POOL = "workspace.default.dim_pool"
TARGET = "workspace.default.historical_v3_swaps"
DEFAULT_ARCHIVE_DATE = "2026-12-24"


def decode_amount(word: str) -> str:
    return str(int.from_bytes(bytes.fromhex(word), "big", signed=True))


def prepare_swaps(
    day: date,
    logs: pl.DataFrame,
    verified_addresses: set[str],
) -> pl.DataFrame:
    pools = pl.DataFrame(
        {"pool_address": sorted(verified_addresses)},
        schema={"pool_address": pl.String},
    )

    return (
        logs.join(pools, on="pool_address", how="semi")
        .unique(["transaction_hash", "log_index"], keep="first")
        .select(
            pl.lit(1, dtype=pl.Int64).alias("chain_id"),
            pl.lit(day, dtype=pl.Date).alias("archive_date"),
            "pool_address",
            "transaction_hash",
            "log_index",
            "block_number",
            "block_hash",
            pl.col("block_timestamp").dt.convert_time_zone("UTC").dt.cast_time_unit("us").alias("block_timestamp_utc"),
            pl.col("data").str.slice(2, 64).map_elements(decode_amount, return_dtype=pl.String).alias("amount0_raw"),
            pl.col("data").str.slice(66, 64).map_elements(decode_amount, return_dtype=pl.String).alias("amount1_raw"),
        )
    )


def merge_rows(spark: SparkSession, frame: DataFrame, table: str, keys: tuple[str, ...]) -> None:
    view = "incoming_" + table.rsplit(".", 1)[-1]
    frame.createOrReplaceTempView(view)
    condition = " AND ".join(f"target.{key}= incoming.{key}" for key in keys)

    statement = f"""
        MERGE INTO {table} AS target
        USING {view} AS incoming
        ON {condition}
        WHEN NOT MATCHED THEN INSERT *
    """
    spark.sql(statement).show()  # pyright: ignore[reportUnknownMemberType]


def main(archive_date: str = DEFAULT_ARCHIVE_DATE) -> None:
    day = date.fromisoformat(archive_date)
    logs = scan_swap_candidates(day).collect(engine="streaming")
    candidates = set(logs["pool_address"].unique().to_list())

    spark = DatabricksSession.builder.getOrCreate()
    pool_table = spark.table(DIM_POOL)
    known_pools = {
        cast(str, row.pool_address) for row in pool_table.where("chain_id = 1").select("pool_address").collect()
    }

    new_addresses = sorted(candidates - known_pools)
    new_pool_rows = discover_pools(new_addresses)

    if new_pool_rows:
        pool_df = spark.createDataFrame(new_pool_rows, schema=pool_table.schema)
        merge_rows(spark, pool_df, DIM_POOL, ("chain_id", "pool_address"))

    new_pool_addresses = {row[1] for row in new_pool_rows}
    verified_addresses = (candidates & known_pools) | new_pool_addresses

    swaps = prepare_swaps(day, logs, verified_addresses)

    print(f"{day}: {len(verified_addresses)} Uniswap V3 pools, {swaps.height} swaps")
    swap_df = spark.createDataFrame(swaps.to_arrow())  # pyright: ignore[reportAny]
    merge_rows(spark, swap_df, TARGET, ("chain_id", "transaction_hash", "log_index"))


def cli() -> None:
    parser = ArgumentParser()
    _ = parser.add_argument("--archive-date", default=DEFAULT_ARCHIVE_DATE)
    main(archive_date=cast(str, parser.parse_args().archive_date))


if __name__ == "__main__":
    cli()
