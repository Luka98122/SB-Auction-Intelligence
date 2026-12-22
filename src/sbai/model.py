"""Train, evaluate and use the price model.

The model does not predict a price from scratch. It starts from the item's recent market
price (see history.py) and learns how far this particular item should sit from it.
"""

import json
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .features import CATEGORICAL, build, extract
from .history import LEVELS, add_history, recent_sales
from .nbt import decode_item

PARAMS = {
    "objective": "l1",  # sale prices have wild outliers; the median ignores them
    "learning_rate": 0.08,
    "num_leaves": 255,
    "min_data_in_leaf": 40,
    "feature_fraction": 0.5,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 5,
    "max_bin": 127,
    "cat_smooth": 30,
    "min_data_per_group": 30,
    "seed": 42,
    "verbosity": -1,
}
MAX_ROUNDS = 1000
WARMUP_HOURS = 12  # the first rows have no market history to learn from
CATEGORIES = ["key", *CATEGORICAL]
MARKET_COLUMNS = sorted({c for cols in LEVELS.values() for c in cols} - {"level_band"} | {"pet_level"})


def load_sales(path: str | Path):
    """BIN sales in time order, and their encoded items in the same order.

    Bidding wars (under 2% of sales) are a different process, so they are left out. The
    encoded items are most of the file: they stay in Arrow, where pandas can't copy them.
    """
    sales = pd.read_parquet(path, columns=["auction_uuid", "final_price", "bin", "end_time"])
    sales = sales[(sales["bin"] == 1) & (sales["final_price"] > 0)].sort_values(["end_time", "auction_uuid"])
    items = pq.read_table(path, columns=["item_bytes"])["item_bytes"].take(pa.array(sales.index))
    return sales.reset_index(drop=True), items


def design_matrix(frame, history, columns=None, categories=None):
    """Model inputs. Pass a trained model's `columns` and `categories` to match it."""
    # One dtype throughout: with any float64 column LightGBM would copy everything to float64.
    data = {c: frame[c].astype("float32") for c in frame if c not in {"name", "rarity", *CATEGORIES}}
    data |= {c: history[c] for c in history}
    for column in CATEGORIES:
        levels = categories[column] if categories else sorted(frame[column].dropna().unique())
        known = frame[column].where(frame[column].isin(levels))
        data[column] = pd.Categorical(known, categories=levels)
    matrix = pd.DataFrame(data, index=frame.index)
    return matrix if columns is None else matrix.reindex(columns=columns)


def score(actual: np.ndarray, predicted: np.ndarray) -> dict:
    """Accuracy of predicted coin prices."""
    log_error = np.log(predicted) - np.log(actual)
    error = np.abs(predicted / actual - 1)
    centred = np.log(actual) - np.log(actual).mean()
    return {
        "sales": int(len(actual)),
        "log_rmse": float(np.sqrt(np.mean(log_error**2))),
        "median_error": float(np.median(error)),
        "within_10pct": float(np.mean(error <= 0.10)),
        "within_25pct": float(np.mean(error <= 0.25)),
        "log_r2": float(1 - np.sum(log_error**2) / np.sum(centred**2)),
    }


def train(dataset: str | Path, out: str | Path, rounds: int = MAX_ROUNDS) -> dict:
    """Train on the past, tune on the next day, test on the last day, then refit on it all."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sales, items = load_sales(dataset)
    print(f"Decoding {len(sales):,} BIN sales...")
    frame, failed = build(items)
    del items
    price, count = sales["final_price"].to_numpy(float), frame["count"].fillna(1).to_numpy(float)
    unit_price = price / count
    print(f"{failed:,} could not be decoded. Building market history...")
    history = add_history(frame, unit_price, sales["end_time"])

    end = sales["end_time"]
    test = end >= end.max() - pd.Timedelta(days=1)
    valid = ~test & (end >= end.max() - pd.Timedelta(days=2))
    fit = ~test & ~valid & (end >= end.min() + pd.Timedelta(hours=WARMUP_HOURS))

    # Items never seen before start from the overall median price of the training period.
    fallback = float(np.median(np.log(unit_price[fit])))
    base = history["reference"].astype("float64").fillna(fallback).to_numpy()
    target = np.log(unit_price) - base
    # Category lists come from the training period only, so new items count as unknown.
    known = {c: sorted(frame.loc[fit, c].dropna().unique()) for c in CATEGORIES}
    matrix = design_matrix(frame, history, categories=known)

    print(f"Training on {fit.sum():,} sales, tuning on {valid.sum():,}, testing on {test.sum():,}...")
    train_set = lgb.Dataset(matrix[fit], target[fit])
    booster = lgb.train(
        PARAMS, train_set, rounds,
        valid_sets=[lgb.Dataset(matrix[valid], target[valid], reference=train_set)],
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    predicted = np.exp(base[test] + booster.predict(matrix[test])) * count[test]
    actual = price[test]
    market = np.exp(base[test]) * count[test]
    over_100k = actual >= 100_000
    gain = pd.Series(booster.feature_importance("gain"), booster.feature_name())
    metrics = {
        "period": [str(end.min()), str(end.max())],
        "test_from": str(end[test].min()),
        "rounds": booster.best_iteration,
        "undecodable": failed,
        "model": score(actual, predicted),
        "model_over_100k": score(actual[over_100k], predicted[over_100k]),
        "recent_median": score(actual, market),
        "recent_median_over_100k": score(actual[over_100k], market[over_100k]),
        "importance": (gain / gain.sum()).nlargest(20).round(4).to_dict(),
    }
    pd.DataFrame({
        "auction_uuid": sales.loc[test, "auction_uuid"], "end_time": end[test],
        "name": frame.loc[test, "name"], "key": frame.loc[test, "key"],
        "actual": actual, "predicted": predicted, "market": market,
    }).to_parquet(out / "test_predictions.parquet", index=False)

    print("Refitting on every sale...")
    del matrix, train_set
    everything = end >= end.min() + pd.Timedelta(hours=WARMUP_HOURS)
    known = {c: sorted(frame[c].dropna().unique()) for c in CATEGORIES}
    matrix = design_matrix(frame, history, categories=known)
    final = lgb.train(PARAMS, lgb.Dataset(matrix[everything], target[everything]), booster.best_iteration)
    final.save_model(out / "model.txt")

    market_rows = frame[MARKET_COLUMNS].assign(unit_price=unit_price, end_time=end)
    recent_sales(market_rows).to_parquet(out / "market.parquet", index=False)
    meta = {"columns": list(matrix.columns), "categories": known, "fallback": fallback}
    (out / "meta.json").write_text(json.dumps(meta))
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n")
    return metrics


def predict(item_bytes: str, model_dir: str | Path, at=None) -> dict:
    """Price one item, as of `at` (default: just after the newest sale the model knows)."""
    model_dir = Path(model_dir)
    meta = json.loads((model_dir / "meta.json").read_text())
    market = pd.read_parquet(model_dir / "market.parquet")
    row = extract(decode_item(item_bytes))
    when = pd.Timestamp(at) if at else market["end_time"].max() + pd.Timedelta(minutes=5)
    past = market[(market["key"] == row["key"]) & (market["end_time"] <= when)]

    item = pd.DataFrame([row]).reindex(columns=sorted({*row, *MARKET_COLUMNS}))
    item["pet_level"] = item["pet_level"].astype("float32")
    both = pd.concat([past, item[MARKET_COLUMNS].assign(unit_price=np.nan, end_time=when)], ignore_index=True)
    history = add_history(both, both["unit_price"].to_numpy(float), both["end_time"]).tail(1)
    history.index = item.index

    matrix = design_matrix(item, history, meta["columns"], meta["categories"])
    reference = float(history["reference"].iloc[0])
    base = meta["fallback"] if np.isnan(reference) else reference
    booster = lgb.Booster(model_file=model_dir / "model.txt")
    count = row["count"]
    return {
        "name": row["name"],
        "rarity": row["rarity"],
        "count": count,
        "price": round(float(np.exp(base + booster.predict(matrix)[0]) * count)),
        "recent_median": None if np.isnan(reference) else round(float(np.exp(reference) * count)),
        "similar_sales": int(history["hist.item.sales"].iloc[0]),
        "as_of": str(when),
    }
