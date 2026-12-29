import json
from datetime import UTC, datetime
from time import monotonic
from typing import TypedDict, cast

from databricks.connect import DatabricksSession
from pyspark.sql import SparkSession
from web3 import Web3
from web3.types import RPCEndpoint
from websockets.sync.client import connect

from web3_pipeline.historical import SWAP_SIGNATURE
from web3_pipeline.load_swaps import DIM_POOL, decode_amount, merge_rows
from web3_pipeline.pool_catalog import RPC_URL, discover_pools

WS_URL = "wss://ethereum-rpc.publicnode.com"
LIVE_TABLE = "workspace.default.live_v3_swaps"
CHECKPOINT = "workspace.default.live_ingestion_checkpoint"
SWAP_TOPIC = "0x" + Web3.keccak(text=SWAP_SIGNATURE).hex()

LIVE_KEY = (
    "chain_id",
    "transaction_hash",
    "log_index",
    "block_hash",
    "removed",
)

CAPTURE_SECONDS = 60
FIRST_RUN_BLOCKS = 10
BLOCKS_PER_BATCH = 20


class SwapLog(TypedDict):
    address: str
    data: str
    transactionHash: str
    logIndex: str
    blockNumber: str
    blockHash: str
    blockTimestamp: str
    removed: bool
    topics: list[str]


class BlockReceipt(TypedDict):
    logs: list[SwapLog]


def collect_events() -> list[SwapLog]:
    swap_topic = "0x" + Web3.keccak(text=SWAP_SIGNATURE).hex()
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "eth_subscribe",
        "params": ["logs", {"topics": [swap_topic]}],
    }

    events: list[SwapLog] = []
    with connect(WS_URL, open_timeout=15) as stream:
        stream.send(json.dumps(request))
        reply = cast(dict[str, object], json.loads(stream.recv(timeout=15)))

        if "error" in reply:
            raise RuntimeError(f"Subscription failed: {reply['error']}")

        print(f"Subscribed: {reply['result']}", flush=True)

        deadline = monotonic() + CAPTURE_SECONDS

        while (remaining := deadline - monotonic()) > 0:
            try:
                message = cast(dict[str, object], json.loads(stream.recv(timeout=remaining)))
            except TimeoutError:
                break

            if message.get("method") == "eth_subscription":
                params = cast(dict[str, SwapLog], message["params"])
                events.append(params["result"])
    return events


def save_events(spark: SparkSession, events: list[SwapLog]) -> None:
    if not events:
        return
    # chain_id = 1 only process Ethereum Mainnet
    known_pools = {
        cast(str, row.pool_address)
        for row in spark.table(DIM_POOL)
        .where("chain_id = 1")
        .select("pool_address")
        .collect()
    }

    addresses  ={event["address"].lower() for event in events}
    new_pools = discover_pools(sorted(addresses - known_pools))
    verified = known_pools | {row[1] for row in new_pools}
    rows: dict[tuple[int | str | datetime, ...], dict[str, int | str | datetime]] = {}
    for event in events:
        pool_address = event["address"].lower()
        if pool_address not in verified:
            continue
        data = event["data"]
        row: dict[str, int | str | datetime] = {
            "chain_id": 1,
            "pool_address": pool_address,
            "transaction_hash": event["transactionHash"].lower(),
            "log_index": int(event["logIndex"], 16),
            "block_number": int(event["blockNumber"], 16),
            "block_hash": event["blockHash"].lower(),
            "block_timestamp_utc": datetime.fromtimestamp(
                int(event["blockTimestamp"], 16), tz=UTC
            ),
            "amount0_raw": decode_amount(data[2:66]),
            "amount1_raw": decode_amount(data[66:130]),
            "removed": event["removed"],
        }
        # Uniquely identify a log
        key = tuple(row[column] for column in LIVE_KEY)
        rows[key] = row

    if rows:
        schema = spark.table(LIVE_TABLE).schema
        incoming = spark.createDataFrame(list(rows.values()), schema=schema)
        merge_rows(spark, incoming, LIVE_TABLE, LIVE_KEY)


def catch_up(spark: SparkSession, w3: Web3) -> None:
    finalized = w3.eth.get_block("finalized")["number"]  # pyright: ignore[reportTypedDictNotRequiredAccess]
    checkpoint = spark.table(CHECKPOINT).where("chain_id = 1").first()

    if checkpoint is None:
        next_block = max(0, finalized - FIRST_RUN_BLOCKS+1)
        _ = spark.sql(  # pyright: ignore[reportUnknownMemberType]
            f"INSERT INTO {CHECKPOINT} VALUES (1, :first_block, :last_block)",
            args={"first_block": next_block, "last_block": next_block - 1},
        ).collect()
    else:
        next_block = cast(int, checkpoint.last_processed_block) + 1

    for first in range(next_block, finalized + 1, BLOCKS_PER_BATCH):
        last = min(first + BLOCKS_PER_BATCH - 1, finalized)
        print(f"Checking finalized blocks {first}-{last}", flush=True)
        events: list[SwapLog] = []

        for block_number in range(first, last + 1):
            response = w3.provider.make_request(RPCEndpoint("eth_getBlockReceipts"), [hex(block_number)])
            if "error" in response:
                raise RuntimeError(
                    f"Block {block_number}: {response['error']}"
                )

            receipts = cast(list[BlockReceipt], response["result"])  # pyright: ignore[reportTypedDictNotRequiredAccess]
            for receipt in receipts:
                for event in receipt["logs"]:
                    if event["topics"][:1] == [SWAP_TOPIC]:
                        events.append(event)
        save_events(spark, events)
        _ = spark.sql(  # pyright: ignore[reportUnknownMemberType]
            f"""
            UPDATE {CHECKPOINT}
            SET last_processed_block = :last_block
            WHERE chain_id = 1
            """,
            args={"last_block": last},
        ).collect()

        print(f"Checkpoint saved at block {last}", flush=True)



def main() ->None:
    spark = DatabricksSession.builder.getOrCreate()
    w3 = Web3(Web3.HTTPProvider(RPC_URL, request_kwargs={"timeout": 30}))

    catch_up(spark, w3)
    events = collect_events()
    print(f"WebSocket received {len(events)} candidate events.", flush=True)
    save_events(spark, events)







if __name__ == "__main__":
    main()
