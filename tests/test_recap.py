from datetime import datetime, timedelta

import pytest
import recap

NOW = datetime(2026, 12, 23, 8)
STATS = {
    "sales": 130_000, "volume": 1_400_000_000_000, "buyers": 20_000, "sellers": 18_000, "bids": 2_600,
    "total": 1_000_000, "first": NOW - timedelta(days=8), "last": NOW - timedelta(minutes=1), "median": 1_000_000,
    "biggest": ("Hyperion", 1_500_000_000), "kinds": [("God Potion 2", 4000)], "size": 2_000_000_000,
    "free": 90_000_000_000, "batches": 1440, "expected": 1440, "previous": 100_000,
}


def field(message, name):
    return next(f["value"] for f in message["embeds"][0]["fields"] if f["name"] == name)


def test_healthy_day():
    message = recap.compose(STATS, NOW)
    assert field(message, "Status") == "Running"
    assert field(message, "Sales scraped") == "**130,000** (+30% on the day before)"
    assert field(message, "Coins traded") == "1.4t"
    assert field(message, "Biggest sale") == "Hyperion for 1.5b"
    assert "269 more days" in field(message, "Database")


@pytest.mark.parametrize("change, status", [
    ({"last": NOW - timedelta(hours=3)}, "Down: last sale was 180 minutes ago"),
    ({"batches": 1300}, "Running, with gaps"),
    ({"free": 5_000_000_000}, "Paused: the disk is nearly full"),
])
def test_problems_are_reported(change, status):
    assert field(recap.compose(STATS | change, NOW), "Status") == status


def test_empty_database_still_makes_a_recap():
    empty = STATS | {"sales": 0, "total": 0, "last": None, "median": None, "biggest": None, "kinds": [], "previous": None}
    assert field(recap.compose(empty, NOW), "Status") == "Down: no sales yet"


def test_webhook_never_appears_in_errors(monkeypatch):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "http://127.0.0.1:9/secret-token")
    with pytest.raises(RuntimeError) as error:
        recap.post({})
    assert "secret-token" not in str(error.value) and error.value.__suppress_context__


def test_next_recap_time():
    assert recap.seconds_until(8, datetime(2026, 1, 1, 7)) == 3600
    assert recap.seconds_until(8, datetime(2026, 1, 1, 8)) == 86400
