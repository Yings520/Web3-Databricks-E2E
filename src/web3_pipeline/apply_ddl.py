from argparse import ArgumentParser
from pathlib import Path
from typing import cast

from databricks.connect import DatabricksSession


def main() -> None:
    parser = ArgumentParser()
    _ = parser.add_argument("ddl_dir", type=Path)
    ddl_dir = cast(Path, parser.parse_args().ddl_dir)

    spark = DatabricksSession.builder.getOrCreate()

    for sql_file in sorted(ddl_dir.iterdir()):
        if sql_file.suffix == ".sql" and sql_file.is_file():
            statement = sql_file.read_text(encoding="utf-8").strip()
            if statement:
                print(f"Applying {sql_file.name}", flush=True)
                _ = spark.sql(statement).collect()  # pyright: ignore[reportUnknownMemberType]


if __name__ == "__main__":
    main()
