"""The pieces joined up: scraper rows, Parquet export, training and prediction."""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from helpers import item_bytes

import scraper
from sbai.export import SCHEMA, write_batches
from sbai.model import predict, train


class FakeSession:
    def __init__(self, payload):
        self.payload = payload

    def get(self, url, timeout):
        return self

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def test_scraper_keeps_sold_auctions_in_utc():
    sold = {"auction_id": "a", "seller": "s", "buyer": "b", "price": 5, "bin": True,
            "timestamp": 1777584000000, "item_bytes": "x"}
    unsold = {k: v for k, v in sold.items() if k != "buyer"}
    payload = {"success": True, "lastUpdated": 1777584060000, "auctions": [sold, unsold]}
    published, rows = scraper.fetch_batch(FakeSession(payload))
    assert published == 1777584060000
    assert rows == [("a", "s", "b", 5, True, datetime(2026, 4, 30, 21, 20), "x")]


def test_scraper_raises_when_the_api_fails():
    with pytest.raises(ValueError, match="Throttled"):
        scraper.fetch_batch(FakeSession({"success": False, "cause": "Throttled"}))


def test_scraper_polls_once_per_batch_whatever_the_drift():
    published = 1_000_000_000
    assert scraper.seconds_until_next(published, 1_000_000 + 12) == 58
    assert scraper.seconds_until_next(published, 1_000_000 + 69) == scraper.RETRY_SECONDS
    assert scraper.seconds_until_next(published, 1_000_000 + 500) == scraper.RETRY_SECONDS
    assert scraper.seconds_until_next(published, 1_000_000 - 500) == scraper.BATCH_SECONDS  # clock is off


class FakeCursor:
    def __init__(self, rows):
        self.rows = rows

    def fetchmany(self, size):
        batch, self.rows = self.rows[:size], self.rows[size:]
        return batch


def test_export_train_predict(tmp_path):
    """Price depends on stars, so a trained model must charge more for more of them."""
    rng = np.random.default_rng(0)
    start = datetime(2026, 5, 1)
    rows = []
    for i in range(4000):
        stars = int(rng.integers(0, 6))
        price = int(1_000_000 * (1 + stars) * rng.lognormal(0, 0.05))
        when = start + pd.Timedelta(minutes=2 * i)
        blob = item_bytes({"id": "SWORD", "upgrade_level": stars}, "Sword", ["LEGENDARY SWORD"])
        rows.append((f"{i:032x}", "seller", "buyer", price, 1, when, blob, when))
    path = tmp_path / "sales.parquet"
    assert write_batches(FakeCursor(rows), path, batch_size=1500) == 4000
    assert pd.read_parquet(path).columns.tolist() == SCHEMA.names

    metrics = train(path, tmp_path / "model", rounds=30)
    assert metrics["model"]["median_error"] < 0.08

    def price(stars):
        blob = item_bytes({"id": "SWORD", "upgrade_level": stars}, "Sword", ["LEGENDARY SWORD"])
        return predict(blob, tmp_path / "model")["price"]

    assert price(0) == pytest.approx(1_000_000, rel=0.1)
    assert price(5) == pytest.approx(6_000_000, rel=0.1)
    unseen = predict(item_bytes({"id": "NEVER_SOLD"}), tmp_path / "model")
    assert unseen["recent_median"] is None and unseen["price"] > 0
