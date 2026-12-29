from itertools import batched
from typing import cast

from databricks.connect import DatabricksSession
from eth_abi.exceptions import DecodingError
from web3 import Web3

from web3_pipeline.load_swaps import DIM_POOL, merge_rows
from web3_pipeline.pool_catalog import RPC_URL, encode_call, read_contracts

DIM_TOKEN = "workspace.default.dim_token"


def decode_token_text(w3: Web3, data: bytes) -> str | None:
    if not data:
        return None

    try:
        # Some older tokens return fixed-length text, such as MKR.
        if len(data) == 32:
            return data.rstrip(b"\x00").decode("utf-8") or None

        (text,) = cast(tuple[str], w3.codec.decode(["string"], data))
        return text or None
    except (DecodingError, UnicodeDecodeError):
        return None


def main() -> None:
    spark = DatabricksSession.builder.getOrCreate()

    statement = f"""
        WITH pool_tokens AS (
            SELECT chain_id, token0_address AS token_address FROM {DIM_POOL}
            UNION ALL
            SELECT chain_id, token1_address AS token_address FROM {DIM_POOL}
        )
        SELECT chain_id, token_address
        FROM pool_tokens
        WHERE chain_id = 1 AND token_address IS NOT NULL
        EXCEPT
        SELECT chain_id, token_address
        FROM {DIM_TOKEN}
    """
    missing_tokens = spark.sql(statement).collect()  # pyright: ignore[reportUnknownMemberType]
    if not missing_tokens:
        print("No new tokens to load.")
        return

    w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 30}))
    methods = [encode_call(w3, name) for name in ("name()", "symbol()")]
    calls = ((cast(str, token.token_address), method) for token in missing_tokens for method in methods)
    results = batched(read_contracts(w3, calls), 2)
    rows = [
        (
            cast(int, token.chain_id),
            cast(str, token.token_address),
            decode_token_text(w3, name_data),
            decode_token_text(w3, symbol_data),
        )
        for token, (name_data, symbol_data) in zip(missing_tokens, results, strict=True)
    ]

    schema = spark.table(DIM_TOKEN).schema
    token_df = spark.createDataFrame(rows, schema=schema)
    merge_rows(spark, token_df, DIM_TOKEN, ("chain_id", "token_address"))


if __name__ == "__main__":
    main()
