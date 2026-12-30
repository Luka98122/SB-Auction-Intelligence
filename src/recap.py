"""Post a daily summary of the scraper to Discord.

    python recap.py           wait for RECAP_HOUR_UTC every day
    python recap.py --now     post one now
    python recap.py --print   show it here instead of posting
"""

import json
import logging
import os
import shutil
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

from sbai.nbt import decode_item, strip_formatting
from scraper import MIN_FREE_GB, connect

COLORS = {"ok": 0x57A55A, "warn": 0xE0A030, "down": 0xD04A3C}
log = logging.getLogger("recap")


def coins(amount: float) -> str:
    for size, unit in ((1e12, "t"), (1e9, "b"), (1e6, "m"), (1e3, "k")):
        if amount >= size * 0.9995:
            return f"{amount / size:.3g}{unit}"
    return f"{amount:.0f}"


def item_kind(item: dict) -> str:
    """A readable name for the kind of item, ignoring reforges, stars and levels."""
    extra = item["tag"]["ExtraAttributes"]
    if "petInfo" in extra:
        return json.loads(extra["petInfo"])["type"].replace("_", " ").title() + " Pet"
    return extra["id"].replace("_", " ").title()


def gather(connection, now: datetime) -> dict:
    """Numbers for the 24 hours up to `now`, without decoding every item."""
    start, before = now - timedelta(days=1), now - timedelta(days=2)
    cursor = connection.cursor()

    def one(query, *values):
        cursor.execute(query, values)
        return cursor.fetchone()

    window = "FROM auctions WHERE end_time > %s AND end_time <= %s"
    sales, volume, buyers, sellers, bids = one(
        "SELECT COUNT(*), COALESCE(SUM(final_price), 0), COUNT(DISTINCT buyer_uuid), "
        f"COUNT(DISTINCT seller_uuid), COALESCE(SUM(NOT bin), 0) {window}", start, now)
    total, first, last = one("SELECT COUNT(*), MIN(end_time), MAX(end_time) FROM auctions")
    first_batch = one("SELECT MIN(published) FROM batches")[0]
    batches = one("SELECT COUNT(*) FROM batches WHERE published > %s AND published <= %s", start, now)[0]
    median = biggest = None
    if sales:
        median = one(f"SELECT final_price {window} ORDER BY final_price LIMIT 1 OFFSET {sales // 2}", start, now)[0]
        # Find the sale first: sorting with the items attached reads every one of them from disk.
        uuid, price = one(f"SELECT auction_uuid, final_price {window} ORDER BY final_price DESC LIMIT 1", start, now)
        blob = one("SELECT item_bytes FROM auctions WHERE auction_uuid = %s", uuid)[0]
        biggest = strip_formatting(decode_item(blob)["tag"]["display"]["Name"]), price

    cursor.execute("SET SESSION information_schema_stats_expiry = 0")
    size = one("SELECT SUM(data_length + index_length) FROM information_schema.tables "
               "WHERE table_schema = DATABASE()")[0]
    previous = one(f"SELECT COUNT(*) {window}", before, start)[0]
    connection.rollback()
    cursor.close()
    since = max(start, first_batch) if first_batch else now
    return {
        "sales": sales, "volume": int(volume), "buyers": buyers, "sellers": sellers, "bids": int(bids),
        "total": total, "first": first, "last": last, "median": median, "biggest": biggest,
        "size": int(size or 0), "free": shutil.disk_usage("/").free,
        "batches": batches, "expected": max(1, round((now - since).total_seconds() / 60)),
        # Yesterday is only comparable if it was scraped in full.
        "previous": previous if first_batch and first_batch <= before else None,
    }


def most_sold(connection, now: datetime) -> list[tuple[str, int]]:
    """The five most sold kinds of item in the 24 hours up to `now`."""
    kinds = Counter()
    cursor = connection.cursor()
    cursor.execute("SELECT item_bytes FROM auctions WHERE end_time > %s AND end_time <= %s",
                   (now - timedelta(days=1), now))
    for (blob,) in cursor:  # streamed, not loaded at once
        try:
            kinds[item_kind(decode_item(blob))] += 1
        except (ValueError, KeyError, IndexError, OSError, EOFError):
            kinds["(unreadable)"] += 1
    cursor.close()
    return kinds.most_common(5)


def health(stats: dict, now: datetime) -> tuple[str, str]:
    """("ok" | "warn" | "down", what to say about it)."""
    silent = (now - stats["last"]).total_seconds() / 60 if stats["last"] else None
    if stats["free"] <= MIN_FREE_GB * 1e9:
        return "down", "Paused: the disk is nearly full"
    if silent is None:
        return "down", "Down: no sales yet"
    if silent > 10:
        return "down", f"Down: last sale was {silent:,.0f} minutes ago"
    if stats["batches"] / stats["expected"] < 0.98:
        return "warn", "Running, with gaps"
    return "ok", "Running"


def days_of_room(stats: dict) -> float | None:
    """Days until the disk limit, at the current rate."""
    room = stats["free"] - MIN_FREE_GB * 1e9
    if room <= 0 or not stats["total"] or not stats["sales"]:
        return None
    return room / (stats["size"] / stats["total"] * stats["sales"])


def compose(stats: dict, now: datetime) -> dict:
    """The Discord message for `stats`."""
    level, status = health(stats, now)
    coverage = min(1, stats["batches"] / stats["expected"])
    scraped = f"**{stats['sales']:,}**"
    if stats["previous"]:
        scraped += f" ({stats['sales'] / stats['previous'] - 1:+.0%} on the day before)"
    disk = f"{stats['size'] / 1e9:.2f} GB used"
    if days := days_of_room(stats):
        disk += f", room for about {days:,.0f} more days" if days < 1000 else ", years of room left"
    fields = [
        ("Status", status, True),
        ("Coverage", f"{coverage:.1%} of minutes", True),
        ("Sales scraped", scraped, False),
        ("Total collected", f"{stats['total']:,}", True),
        ("Database", disk, True),
    ]
    if stats["sales"]:
        name, price = stats["biggest"]
        fields += [
            ("Coins traded", coins(stats["volume"]), True),
            ("Median price", coins(stats["median"]), True),
            ("Won by bidding", f"{stats['bids'] / stats['sales']:.1%}", True),
            ("Players", f"{stats['buyers']:,} buyers, {stats['sellers']:,} sellers", False),
            ("Biggest sale", f"{name} for {coins(price)}", False),
            ("Most sold", "\n".join(f"{kind}: {count:,}" for kind, count in stats["kinds"]), False),
        ]
    return {
        "allowed_mentions": {"parse": []},
        "embeds": [{
            "title": "SkyBlock scraper: last 24 hours", "color": COLORS[level],
            "fields": [{"name": n, "value": str(v)[:1024], "inline": i} for n, v, i in fields],
            "timestamp": now.replace(tzinfo=timezone.utc).isoformat(),
        }],
    }


def post(message: dict):
    # Errors are reported by status alone: the URL is a secret, and exceptions quote it.
    try:
        response = requests.post(os.environ["DISCORD_WEBHOOK_URL"], json=message, timeout=15)
    except requests.RequestException as error:
        raise RuntimeError(f"could not reach Discord ({type(error).__name__})") from None
    if not response.ok:
        raise RuntimeError(f"Discord answered {response.status_code}")


def build() -> dict:
    now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    connection = connect()
    try:
        return compose(gather(connection, now) | {"kinds": most_sold(connection, now)}, now)
    finally:
        connection.close()


def seconds_until(hour: int, now: datetime) -> float:
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return ((target if target > now else target + timedelta(days=1)) - now).total_seconds()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if "--print" in sys.argv:
        print(json.dumps(build(), indent=2, ensure_ascii=False))
        return
    if not os.getenv("DISCORD_WEBHOOK_URL"):
        log.warning("DISCORD_WEBHOOK_URL is not set, so there is nothing to do. See helper/set-webhook.sh")
        if "--now" in sys.argv:
            sys.exit(1)
        while True:
            time.sleep(86400)
    if "--now" in sys.argv:
        post(build())
        log.info("Recap posted")
        return
    while True:
        wait = seconds_until(int(os.getenv("RECAP_HOUR_UTC", "8")), datetime.now(timezone.utc))
        log.info("Next recap in %.1f hours", wait / 3600)
        time.sleep(wait + 1)
        for attempt in range(6):
            try:
                post(build())
                log.info("Recap posted")
                break
            except Exception as error:  # a failed recap must not end tomorrow's
                log.error("Recap failed: %s", error)
                time.sleep(300)


if __name__ == "__main__":
    main()
