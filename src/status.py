"""Serve the scraper's live status as JSON on port 7600."""

import json
import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mysql.connector

from recap import days_of_room, gather, health
from sbai.nbt import decode_item, strip_formatting
from scraper import connect

LIVE_SECONDS = 5  # how long an answer is reused
DAY_SECONDS = 120  # the day's totals scan every sale of the day, so they refresh less often
log = logging.getLogger("status")


def iso(when: datetime | None) -> str | None:
    return when.isoformat() + "Z" if when else None


def fill(counts: dict, start: datetime, step: timedelta, slots: int, first: datetime | None) -> list[dict]:
    """One entry per slot. A slot with nothing in it is None, or absent before `first`."""
    times = [start + step * i for i in range(slots)]
    return [{"at": iso(t), "sales": counts.get(t)} for t in times if first and t + step > first]


def live(connection, now: datetime) -> dict:
    cursor = connection.cursor()

    def rows(query, *values):
        cursor.execute(query, values)
        return cursor.fetchall()

    minute, hour = now.replace(second=0), now.replace(minute=0, second=0)
    first, last, total, batches = rows("SELECT MIN(published), MAX(published), COALESCE(SUM(sales), 0), COUNT(*) FROM batches")[0]
    minutes = {t.replace(second=0): n for t, n in rows(
        "SELECT published, sales FROM batches WHERE published >= %s", minute - timedelta(minutes=61))}
    hours = {datetime.strptime(t, "%Y-%m-%d %H"): int(n) for t, n in rows(
        "SELECT DATE_FORMAT(published, '%Y-%m-%d %H') h, SUM(sales) FROM batches WHERE published >= %s GROUP BY h",
        hour - timedelta(hours=47))}
    recent = []
    for price, is_bin, ended, blob in rows(
            "SELECT final_price, bin, end_time, item_bytes FROM auctions ORDER BY end_time DESC LIMIT 12"):
        try:
            name = strip_formatting(decode_item(blob)["tag"]["display"]["Name"])
        except (ValueError, KeyError, IndexError, OSError, EOFError):
            name = "(unreadable item)"
        recent.append({"name": name, "price": price, "bin": bool(is_bin), "at": iso(ended)})
    cursor.close()
    # A batch shows up 10 to 15 seconds after its minute, so the two newest slots may be pending.
    per_minute = fill(minutes, minute - timedelta(minutes=61), timedelta(minutes=1), 60, first)
    return {
        "first_batch": iso(first), "last_batch": iso(last), "total": int(total), "batches": batches,
        "minutes": per_minute, "last_hour": sum(m["sales"] or 0 for m in per_minute),
        "hours": fill(hours, hour - timedelta(hours=47), timedelta(hours=1), 48, first),
        "recent": recent,
    }


class Status:
    """Builds the answer, reusing recent results so that viewers can't load the database."""

    def __init__(self):
        self.lock = threading.Lock()
        self.connection = None
        self.day, self.day_at = None, -DAY_SECONDS
        self.answer, self.answer_at = None, -LIVE_SECONDS

    def get(self) -> bytes:
        with self.lock:
            if time.monotonic() - self.answer_at >= LIVE_SECONDS:
                self.answer = json.dumps(self.build(), ensure_ascii=False).encode()
                self.answer_at = time.monotonic()
            return self.answer

    def build(self) -> dict:
        if self.connection is None:
            self.connection = connect()
        self.connection.ping(reconnect=True, attempts=2, delay=1)
        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        if time.monotonic() - self.day_at >= DAY_SECONDS:
            self.day, self.day_at = gather(self.connection, now), time.monotonic()
        current = live(self.connection, now)
        self.connection.rollback()  # end the read, so the next one sees new sales
        day = self.day
        last = datetime.fromisoformat(current["last_batch"][:-1]) if current["last_batch"] else None
        level, text = health(day | {"last": last}, now)
        text = text.replace("last sale", "last batch")
        return current | {
            "now": iso(now), "level": level, "status": text,
            "day": {
                "sales": day["sales"], "previous": day["previous"], "volume": day["volume"],
                "median": day["median"], "buyers": day["buyers"], "sellers": day["sellers"], "bids": day["bids"],
                "biggest": day["biggest"] and {"name": day["biggest"][0], "price": day["biggest"][1]},
                "batches": day["batches"], "expected": day["expected"],
            },
            "disk": {"used": day["size"], "free": day["free"], "days": days_of_room(day)},
        }


class Handler(BaseHTTPRequestHandler):
    status = Status()

    def do_GET(self):
        try:
            code, body = 200, self.status.get()
        except mysql.connector.Error as error:
            log.error("Database problem: %s", error)
            code, body = 503, b'{"error": "The scraper database is not answering."}'
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    log.info("Status on port 7600")
    ThreadingHTTPServer(("0.0.0.0", 7600), Handler).serve_forever()
