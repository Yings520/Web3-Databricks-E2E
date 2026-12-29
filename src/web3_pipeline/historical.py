from datetime import date

import polars as pl
from web3 import Web3

SWAP_SIGNATURE = "Swap(address,address,int256,int256,uint160,uint128,int24)"


def scan_swap_candidates(day: date) -> pl.LazyFrame:
    path = f"s3://aws-public-blockchain/v1.0/eth/logs/date={day.isoformat()}/*.parquet"
    swap_topic = "0x" + Web3.keccak(text=SWAP_SIGNATURE).hex()

    return (
        pl.scan_parquet(
            path,
            storage_options={
                "aws_region": "us-east-2",
                "aws_skip_signature": "true",
                "aws_virtual_hosted_style_request": "true",
            },
        )
        .filter(pl.col("topics").list.first() == swap_topic)
        .select(
            pl.col("address").str.to_lowercase().alias("pool_address"),
            "transaction_hash",
            "log_index",
            "block_number",
            "block_hash",
            "block_timestamp",
            "data",
        )
    )
