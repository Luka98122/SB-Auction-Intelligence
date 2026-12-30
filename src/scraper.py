"""Poll Hypixel's recently ended auctions and store every sale in MySQL."""

import logging
import os
import shutil
import time
from datetime import datetime, timezone

import mysql.connector
import requests

ENDED_URL = "https://api.hypixel.net/v2/skyblock/auctions_ended"
# Hypixel publishes a new batch every minute and drops the old one. Batches do not overlap,
# so a batch that is not fetched during its minute is lost.
BATCH_SECONDS = 60
PUBLISH_DELAY = 10  # a batch usually appears about this long after its timestamp
RETRY_SECONDS = 5

# Stop collecting before the disk fills up, for the sake of whatever else runs on the machine.
MIN_FREE_GB = float(os.getenv("MIN_FREE_GB", "20"))

INSERT = """
INSERT IGNORE INTO auctions
    (auction_uuid, seller_uuid, buyer_uuid, final_price, bin, end_time, item_bytes)
VALUES (%s, %s, %s, %s, %s, %s, %s)
"""
# One row per batch fetched, which makes missed minutes visible.
CREATE_BATCHES = """
CREATE TABLE IF NOT EXISTS batches (
    published DATETIME PRIMARY KEY,
    sales INT NOT NULL
)
"""

log = logging.getLogger("scraper")


def connect():
    """Connect to MySQL, waiting for it to come up."""
    while True:
        try:
            return mysql.connector.connect(
                host=os.getenv("DB_HOST", "db"),
                user=os.getenv("DB_USER"),
                password=os.getenv("DB_PASSWORD"),
                database=os.getenv("DB_NAME"),
            )
        except mysql.connector.Error as error:
            log.warning("Database not ready: %s. Retrying in 5s", error)
            time.sleep(5)


def utc(milliseconds: int) -> datetime:
    return datetime.fromtimestamp(milliseconds / 1000, timezone.utc).replace(tzinfo=None, microsecond=0)


def fetch_batch(session) -> tuple[int, list[tuple]]:
    """When the current batch was published (ms), and a row per auction that found a buyer."""
    response = session.get(ENDED_URL, timeout=10)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise ValueError(f"API reported failure: {payload.get('cause', 'no cause given')}")
    rows = [
        (
            auction["auction_id"],
            auction["seller"],
            auction["buyer"],
            auction["price"],
            auction.get("bin", False),
            utc(auction["timestamp"]),
            auction["item_bytes"],
        )
        for auction in payload.get("auctions", [])
        if auction.get("buyer")
    ]
    return payload["lastUpdated"], rows


def store(connection, published: int, rows: list[tuple]):
    """Save one batch, reconnecting first if MySQL dropped the connection."""
    connection.ping(reconnect=True, attempts=5, delay=2)
    cursor = connection.cursor()
    try:
        if rows:
            cursor.executemany(INSERT, rows)
        cursor.execute("INSERT IGNORE INTO batches VALUES (%s, %s)", (utc(published), len(rows)))
        connection.commit()
    finally:
        cursor.close()


def seconds_until_next(published: int, now: float) -> float:
    """How long to wait for the batch after the one published at `published` (ms)."""
    due = published / 1000 + BATCH_SECONDS + PUBLISH_DELAY
    return min(max(due - now, RETRY_SECONDS), BATCH_SECONDS)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    connection = connect()
    cursor = connection.cursor()
    cursor.execute(CREATE_BATCHES)
    cursor.close()
    session = requests.Session()
    last = None
    log.info("Scraper started")
    while True:
        wait = RETRY_SECONDS
        try:
            free_gb = shutil.disk_usage("/").free / 1e9
            if free_gb < MIN_FREE_GB:
                log.error("Paused: %.1f GB of disk left, below the %.0f GB limit", free_gb, MIN_FREE_GB)
                time.sleep(BATCH_SECONDS)
                continue
            published, rows = fetch_batch(session)
            if published != last:
                store(connection, published, rows)
                missed = round((published - last) / 1000 / BATCH_SECONDS) - 1 if last else 0
                log.info("Stored %d sales%s", len(rows), f", {missed} batches missed before this" if missed > 0 else "")
                last = published
                wait = seconds_until_next(published, time.time())
        except (requests.RequestException, mysql.connector.Error, ValueError, KeyError) as error:
            log.error("Poll failed: %s. Retrying in %ds", error, wait)
        time.sleep(wait)


if __name__ == "__main__":
    main()
