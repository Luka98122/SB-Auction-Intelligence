"""Point-in-time market history: what did this kind of item sell for *before* now?

Every value is computed only from sales that ended at least `DELAY_SECONDS` earlier, so
no row sees its own price or the future.
"""

import numpy as np
import pandas as pd

DELAY_SECONDS = 120  # the scraper polls once a minute; allow for a late poll

# Coarse to fine. The finest level with enough sales becomes the reference price.
LEVELS = {
    "item": ["key", "rarity"],
    "variant": ["key", "rarity", "recombobulated", "stars", "level_band", "skin", "dye"],
    "exact": ["key", "rarity", "recombobulated", "stars", "level_band", "skin", "dye",
              "reforge", "held_item", "potato_books", "enchant_levels", "gem_quality", "count"],
}
WINDOWS = {"item": 50, "variant": 20, "exact": 10}


def _codes(frame: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return frame.groupby(columns, dropna=False, sort=False, observed=True).ngroup().to_numpy()


def _with_level_band(frame: pd.DataFrame) -> pd.DataFrame:
    columns = sorted({c for level in LEVELS.values() for c in level} - {"level_band"})
    return frame[columns].assign(level_band=(frame["pet_level"] // 10).fillna(-1))


def add_history(frame: pd.DataFrame, unit_price: np.ndarray, end_time: pd.Series) -> pd.DataFrame:
    """History features for `frame`, which must be sorted by `end_time`.

    Rows whose `unit_price` is NaN get features but contribute nothing to later rows.
    """
    seconds = end_time.astype("datetime64[s]").astype("int64").to_numpy()
    if (np.diff(seconds) < 0).any():
        raise ValueError("frame must be sorted by end_time")
    seconds = seconds - seconds[0] + DELAY_SECONDS
    span = int(seconds[-1]) + 1
    log_price = np.log(unit_price)
    keyed = _with_level_band(frame)

    out = {}
    for level, columns in LEVELS.items():
        codes = _codes(keyed, columns)
        known = np.flatnonzero(~np.isnan(log_price))
        order = known[np.lexsort((seconds[known], codes[known]))]
        group = pd.Series(codes[order])
        past = pd.Series(log_price[order])
        rolling = past.groupby(group, sort=False).rolling(WINDOWS[level], min_periods=1)
        median = rolling.median().to_numpy()
        spread = (rolling.quantile(0.75) - rolling.quantile(0.25)).to_numpy()
        low = rolling.quantile(0.1).to_numpy()
        position = past.groupby(group, sort=False).cumcount().to_numpy() + 1

        # Last sale of the same group that ended DELAY_SECONDS or more before each row.
        timeline = codes[order].astype("int64") * span + seconds[order]
        wanted = codes.astype("int64") * span + seconds - DELAY_SECONDS
        last = np.searchsorted(timeline, wanted, side="right") - 1
        found = last >= 0
        found[found] = codes[order][last[found]] == codes[found]
        # Rows without one point at a blank entry appended to every column.
        last = np.where(found, last, len(order))

        def pick(values, blank=np.nan):
            return np.append(np.asarray(values, dtype="float64"), blank)[last]

        columns_out = {
            "median": pick(median),
            "low": pick(low),
            "spread": pick(spread),
            "last": pick(past),
            # Capped, so a model sees the same value whether it has all sales or only recent ones.
            "sales": pick(position, 0).clip(max=WINDOWS[level]),
            "age_hours": (seconds - pick(seconds[order])) / 3600,
        }
        out |= {f"hist.{level}.{name}": v.astype("float32") for name, v in columns_out.items()}

    history = pd.DataFrame(out, index=frame.index)
    history["reference"] = reference_price(history)
    return history


def recent_sales(frame: pd.DataFrame) -> pd.DataFrame:
    """The rows of `frame` that `add_history` needs to describe any later item."""
    keyed = _with_level_band(frame)
    keep = np.zeros(len(frame), dtype=bool)
    for level, columns in LEVELS.items():
        from_end = keyed.groupby(columns, dropna=False, observed=True).cumcount(ascending=False)
        keep |= (from_end < WINDOWS[level]).to_numpy()
    return frame[keep]


def reference_price(history: pd.DataFrame) -> pd.Series:
    """Log price from the most specific level that has at least three sales."""
    reference = pd.Series(np.nan, index=history.index, dtype="float32")
    for minimum in (3, 1):
        for level in reversed(LEVELS):
            usable = history[f"hist.{level}.median"].where(history[f"hist.{level}.sales"] >= minimum)
            reference = reference.fillna(usable)
    return reference
