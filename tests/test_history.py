import numpy as np
import pandas as pd
import pytest

from sbai.history import LEVELS, add_history, recent_sales

COLUMNS = {c for cols in LEVELS.values() for c in cols} - {"level_band"} | {"pet_level"}


def market(keys, seconds):
    frame = pd.DataFrame({c: 0.0 for c in COLUMNS}, index=range(len(keys))).assign(key=keys)
    return frame, pd.Series(pd.Timestamp("2026-05-01") + pd.to_timedelta(seconds, unit="s"))


def test_only_earlier_sales_of_the_same_item_count():
    frame, time = market(["A", "B", "A", "A"], [0, 10, 1000, 2000])
    history = add_history(frame, np.array([100.0, 5.0, 300.0, 9999.0]), time)
    assert history["hist.item.sales"].tolist() == [0, 0, 1, 2]
    assert np.isnan(history["hist.item.median"][0])
    assert np.exp(history["hist.item.last"][3]) == pytest.approx(300, rel=1e-4)
    assert history["hist.item.age_hours"][3] == pytest.approx(1000 / 3600)


def test_sales_the_scraper_could_not_have_seen_yet_are_hidden():
    frame, time = market(["A", "A", "A"], [0, 60, 180])
    history = add_history(frame, np.array([100.0, 200.0, 300.0]), time)
    assert history["hist.item.sales"].tolist() == [0, 0, 2]


def test_changing_the_future_changes_nothing():
    rng = np.random.default_rng(0)
    frame, time = market(list(rng.choice(["A", "B", "C"], 400)), np.sort(rng.integers(0, 50_000, 400)))
    price = rng.lognormal(10, 1, 400)
    changed = price.copy()
    changed[200:] *= 1000
    before, after = add_history(frame, price, time), add_history(frame, changed, time)
    pd.testing.assert_frame_equal(before[:201], after[:201])


def test_recent_sales_are_enough_to_describe_a_later_item():
    rng = np.random.default_rng(1)
    frame, time = market(list(rng.choice(["A", "B"], 600)), np.arange(600) * 300)
    frame["stars"] = rng.integers(0, 4, 600).astype(float)
    price = rng.lognormal(10, 1, 600)
    full = add_history(frame, price, time).tail(1)
    kept = recent_sales(frame[:-1].assign(price=price[:-1], time=time[:-1]))
    assert len(kept) < 400
    short = pd.concat([kept, frame.tail(1).assign(price=price[-1], time=time.iloc[-1])])
    again = add_history(short[frame.columns], short["price"].to_numpy(), short["time"]).tail(1)
    pd.testing.assert_frame_equal(full, again)


def test_rejects_unsorted_sales():
    frame, time = market(["A", "A"], [10, 0])
    with pytest.raises(ValueError, match="sorted"):
        add_history(frame, np.array([1.0, 2.0]), time)
