"""Copy the scraper's MySQL table into the Parquet file the model trains on."""

import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

SCHEMA = pa.schema([
    ("auction_uuid", pa.string()), ("seller_uuid", pa.string()), ("buyer_uuid", pa.string()),
    ("final_price", pa.int64()), ("bin", pa.int64()), ("end_time", pa.timestamp("us")),
    ("item_bytes", pa.string()), ("created_at", pa.timestamp("us")),
])


def write_batches(cursor, path: Path, batch_size: int = 50_000) -> int:
    """Stream rows from an executed cursor to `path`, so the table never sits in memory."""
    total = 0
    partial = path.with_name(path.name + ".partial")
    with pq.ParquetWriter(partial, SCHEMA, compression="zstd") as writer:
        while rows := cursor.fetchmany(batch_size):
            columns = [pa.array(values, type=field.type) for values, field in zip(zip(*rows), SCHEMA)]
            writer.write_table(pa.Table.from_arrays(columns, schema=SCHEMA))
            total += len(rows)
            print(f"  {total:,} rows")
    partial.replace(path)
    return total


def export(path: str | Path) -> int:
    import mysql.connector

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        database=os.environ["MYSQL_DATABASE"],
    )
    try:
        cursor = connection.cursor()  # unbuffered: rows stream from the server
        cursor.execute(f"SELECT {', '.join(SCHEMA.names)} FROM auctions")
        return write_batches(cursor, path)
    finally:
        connection.close()
