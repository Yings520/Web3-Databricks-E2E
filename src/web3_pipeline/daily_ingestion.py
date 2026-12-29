from argparse import ArgumentParser
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPResponse
from typing import cast
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree

from databricks.connect import DatabricksSession
from pyspark.sql import DataFrame, Row, SparkSession

from web3_pipeline.load_swaps import main as load_swaps
from web3_pipeline.load_swaps import merge_rows
from web3_pipeline.load_tokens import main as load_tokens

CHECKPOINT = "workspace.default.live_ingestion_checkpoint"
RESULTS = "workspace.default.daily_swap_reconciliation"
ONE_DAY = timedelta(days=1)

def archive_available(day: date) ->bool:
    query = urlencode(
        {
            "list-type": "2",
            "prefix": f"v1.0/eth/logs/date={day.isoformat()}/part-",
            "max-keys":1,
        }
    )

    url = f"https://aws-public-blockchain.s3.us-east-2.amazonaws.com/?{query}"

    with cast(HTTPResponse, urlopen(url, timeout=20)) as response:
        listing  = ElementTree.fromstring(response.read())

    return listing.find("./{*}Contents") is not None


def compare_swaps(spark: SparkSession, day: date, first_block: int, last_block: int) -> DataFrame:
    return spark.sql(  # pyright: ignore[reportUnknownMemberType]
        """
        WITH aws AS (
            SELECT *
            FROM workspace.default.historical_v3_swaps
            WHERE archive_date = CAST(:archive_date AS DATE)
              AND block_number BETWEEN :first_block AND :last_block
        ),
        live AS (
            SELECT l.*
            FROM workspace.default.live_v3_swaps AS l
            LEFT ANTI JOIN workspace.default.live_v3_swaps AS r
                ON r.chain_id = l.chain_id
               AND r.transaction_hash = l.transaction_hash
               AND r.log_index = l.log_index
               AND r.block_hash = l.block_hash
               AND r.removed = TRUE
            WHERE l.removed = FALSE
              AND CAST(l.block_timestamp_utc AS DATE) = CAST(:archive_date AS DATE)
              AND l.block_number BETWEEN :first_block AND :last_block
        ),
        comparison AS (
            SELECT CASE
                WHEN l.transaction_hash IS NULL THEN 'aws_only'
                WHEN a.transaction_hash IS NULL THEN 'live_only'
                WHEN NOT (
                    a.block_hash <=> l.block_hash
                    AND a.amount0_raw <=> l.amount0_raw
                    AND a.amount1_raw <=> l.amount1_raw
                ) THEN 'different'
                ELSE 'matched'
            END AS result
            FROM aws AS a
            FULL OUTER JOIN live AS l
                ON a.chain_id = l.chain_id
               AND a.transaction_hash = l.transaction_hash
               AND a.log_index = l.log_index
        )
        SELECT
            CAST(:archive_date AS DATE) AS archive_date,
            CAST(:first_block AS BIGINT) AS first_block,
            CAST(:last_block AS BIGINT) AS last_block,
            COUNT_IF(result = 'matched') AS matched,
            COUNT_IF(result = 'aws_only') AS aws_only,
            COUNT_IF(result = 'live_only') AS live_only,
            COUNT_IF(result = 'different') AS different
        FROM comparison
        """,
        args={
            "archive_date": day.isoformat(),
            "first_block": first_block,
            "last_block": last_block,
        },
    )


def main() -> None:
    parser = ArgumentParser()
    _ = parser.add_argument("--start-date", type=date.fromisoformat, required=True)
    _ = parser.add_argument("--archive-date", default="auto")
    _ = parser.add_argument("--first-block", type=int, default=0)
    _ = parser.add_argument("--last-block", type=int, default=0)

    args = parser.parse_args()
    start_date = cast(date, args.start_date)
    archive_date = cast(str, args.archive_date)
    first_block = cast(int, args.first_block)
    last_block = cast(int, args.last_block)

    spark = DatabricksSession.builder.getOrCreate()
    spark.conf.set("spark.sql.session.timeZone", "UTC")

    if archive_date != "auto":
        if not 0 < first_block <= last_block:
            parser.error("Provide a valid first block and last block")
        day = date.fromisoformat(archive_date)
        compare_swaps(spark, day, first_block, last_block).show()
        return

    # The aggregate returns one row, with NULL for an empty table.
    latest = cast(Row, spark.table(RESULTS).selectExpr("MAX(archive_date) AS day").first())
    latest_day = cast("date | None", latest.day)
    day = max(start_date, latest_day + ONE_DAY) if latest_day else start_date
    yesterday = datetime.now(UTC).date() - ONE_DAY
    checkpoint = cast(Row, spark.table(CHECKPOINT).where("chain_id = 1").first())

    while day <= yesterday:
        if not archive_available(day):
            print(f"Waiting for the AWS archive for {day}.", flush=True)
            return

        load_swaps(archive_date=day.isoformat())
        load_tokens()

        result = compare_swaps(
            spark, day, cast(int, checkpoint.first_block), cast(int, checkpoint.last_processed_block)
        )

        result.show()

        merge_rows(spark, result, RESULTS,("archive_date",))

        day += ONE_DAY


if __name__ == "__main__":
    main()
