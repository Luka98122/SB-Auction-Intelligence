from datetime import datetime, timedelta

from status import fill

MINUTE = timedelta(minutes=1)
START = datetime(2026, 12, 23, 8)


def test_missed_minutes_show_as_missing():
    slots = fill({START: 120, START + 2 * MINUTE: 90}, START, MINUTE, 3, START - MINUTE)
    assert [s["sales"] for s in slots] == [120, None, 90]
    assert slots[0]["at"] == "2026-12-23T08:00:00Z"


def test_time_before_the_first_batch_is_not_a_gap():
    first = START + 2 * MINUTE + timedelta(seconds=10)
    slots = fill({START + 2 * MINUTE: 90}, START, MINUTE, 4, first)
    assert [s["sales"] for s in slots] == [90, None]
    assert fill({}, START, MINUTE, 4, None) == []
