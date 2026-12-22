"""Poll Hypixel's recently ended auctions and store every sale in MySQL."""

import logging
import os
import time
from datetime import datetime, timezone

import mysql.connector
import requests

ENDED_URL = "https://api.hypixel.net/v2/skyblock/auctions_ended"
POLL_SECONDS = 60  # how often Hypixel refreshes the endpoint
RETRY_SECONDS = 10

# Consecutive polls overlap, so ignore auctions that are already stored.
INSERT = """
INSERT IGNORE INTO auctions
    (auction_uuid, seller_uuid, buyer_uuid, final_price, bin, end_time, item_bytes)
VALUES (%s, %s, %s, %s, %s, %s, %s)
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


def fetch_sales(session) -> list[tuple]:
    """Rows for every auction in the current window that found a buyer."""
    response = session.get(ENDED_URL, timeout=10)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise ValueError(f"API reported failure: {payload.get('cause', 'no cause given')}")
    return [
        (
            auction["auction_id"],
            auction["seller"],
            auction["buyer"],
            auction["price"],
            auction.get("bin", False),
            datetime.fromtimestamp(auction["timestamp"] / 1000, timezone.utc).replace(tzinfo=None),
            auction["item_bytes"],
        )
        for auction in payload.get("auctions", [])
        if auction.get("buyer")
    ]


def store(connection, rows: list[tuple]) -> int:
    """Insert rows, reconnecting first if MySQL dropped the connection. Returns new rows."""
    if not rows:
        return 0
    connection.ping(reconnect=True, attempts=5, delay=2)
    cursor = connection.cursor()
    try:
        cursor.executemany(INSERT, rows)
        connection.commit()
        return cursor.rowcount
    finally:
        cursor.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    connection = connect()
    session = requests.Session()
    log.info("Scraper started")
    while True:
        started = time.monotonic()
        try:
            rows = fetch_sales(session)
            log.info("%d sales seen, %d new", len(rows), store(connection, rows))
            wait = POLL_SECONDS
        except (requests.RequestException, mysql.connector.Error, ValueError, KeyError) as error:
            log.error("Poll failed: %s. Retrying in %ds", error, RETRY_SECONDS)
            wait = RETRY_SECONDS
        time.sleep(max(0, wait - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
