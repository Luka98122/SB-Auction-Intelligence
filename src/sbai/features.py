"""Turn a decoded item into a flat row of features."""

import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat

import numpy as np
import pandas as pd
import pyarrow as pa

from .nbt import decode_item, strip_formatting

RARITIES = [
    "COMMON", "UNCOMMON", "RARE", "EPIC", "LEGENDARY", "MYTHIC",
    "DIVINE", "SPECIAL", "VERY SPECIAL", "ULTIMATE",
]
# The rarity line is upper case. Recombobulated items wrap it in an obfuscated letter
# ("a MYTHIC BOOTS a") and shiny ones prefix it ("SHINY LEGENDARY DUNGEON BOOTS").
_RARITY = re.compile(
    r"^(?:\S )?(?:SHINY )?(VERY SPECIAL|" + "|".join(r for r in RARITIES if " " not in r) + r")(?= |$)"
)
_STAT = re.compile(r"^([A-Z][A-Za-z ]{2,24}): \+?(-?[\d,]+(?:\.\d+)?)%?(?: |$)")
_LEVEL = re.compile(r"\[Lvl (\d+)\]")

# Identifiers, timestamps and names: they say who or when, not what the item is.
IGNORED = {
    "id", "uuid", "timestamp", "originTag", "bossId", "spawnedFor", "petInfo", "enchantments",
    "gems", "runes", "attributes", "modifier", "rarity_upgrades", "upgrade_level",
    "dungeon_item_level", "hot_potato_count", "recipient_id", "recipient_name", "cake_owner",
    "mousemat_yaw", "mousemat_pitch", "leaderVotes", "leaderPosition", "date", "color",
}
CATEGORICAL = ["reforge", "held_item", "skin", "dye", "enrichment", "power_scroll"]
GEM_QUALITY = {"ROUGH": 1, "FLAWED": 2, "FINE": 3, "FLAWLESS": 4, "PERFECT": 5}


def parse_rarity(lore: list[str]) -> str | None:
    """Rarity from cleaned lore. It sits at the bottom, so read upwards."""
    for line in reversed(lore):
        match = _RARITY.match(line.strip())
        if match:
            return match.group(1)
    return None


def _item_key(item_id: str, extra: dict, pet: dict) -> str:
    """What a player would search for. Some ids cover many unrelated items."""
    if item_id == "PET":
        return f"PET:{pet.get('type')}"
    if item_id in ("RUNE", "UNIQUE_RUNE") and extra.get("runes"):
        name, level = next(iter(extra["runes"].items()))
        return f"RUNE:{name}:{level}"
    if item_id == "ENCHANTED_BOOK":
        books = sorted((extra.get("enchantments") or {}).items())
        return "BOOK:" + ",".join(f"{name}:{level}" for name, level in books[:4])
    if item_id == "POTION":
        return f"POTION:{extra.get('potion')}:{extra.get('potion_level')}"
    if item_id == "NEW_YEAR_CAKE":
        return f"CAKE:{extra.get('new_years_cake')}"
    if item_id == "ATTRIBUTE_SHARD":
        shard = sorted((extra.get("attributes") or {}).items())
        return "SHARD:" + ",".join(f"{name}:{level}" for name, level in shard)
    for field in ("party_hat_color", "model", "raffle_win"):
        if extra.get(field):
            return f"{item_id}:{extra[field]}"
    return item_id


def extract(item: dict) -> dict:
    """Flatten one decoded item."""
    tag = item.get("tag", {})
    extra = tag.get("ExtraAttributes", {})
    display = tag.get("display", {})
    lore = [strip_formatting(line) for line in display.get("Lore", [])]
    name = strip_formatting(display.get("Name", ""))
    pet = json.loads(extra["petInfo"]) if "petInfo" in extra else {}
    item_id = extra.get("id", "UNKNOWN")
    rarity = parse_rarity(lore) or pet.get("tier")
    enchants = extra.get("enchantments") or {}

    row = {
        "name": name,
        "key": _item_key(item_id, extra, pet),
        "rarity": rarity,
        "rarity_rank": RARITIES.index(rarity) if rarity in RARITIES else np.nan,
        "count": item.get("Count", 1),
        "recombobulated": int(bool(extra.get("rarity_upgrades"))),
        "stars": extra.get("upgrade_level", extra.get("dungeon_item_level", 0)),
        "potato_books": extra.get("hot_potato_count", 0),
        "reforge": extra.get("modifier"),
        "held_item": pet.get("heldItem"),
        "skin": pet.get("skin") or extra.get("skin"),
        "dye": extra.get("dye_item"),
        "enrichment": extra.get("talisman_enrichment"),
        "power_scroll": extra.get("power_ability_scroll"),
        "enchant_count": len(enchants),
        "enchant_levels": sum(enchants.values()),
        "ultimate_level": sum(v for k, v in enchants.items() if k.startswith("ultimate_")),
        "ability_scrolls": len(extra.get("ability_scroll") or []),
        "lore_lines": len(lore),
        "pet_level": np.nan,
        "pet_exp": np.nan,
        "pet_candy": np.nan,
    }
    if pet:
        level = _LEVEL.search(name)
        if level:
            row["pet_level"] = int(level.group(1))
        row["pet_exp"] = float(pet.get("exp", 0))
        row["pet_candy"] = pet.get("candyUsed", 0)

    gems = extra.get("gems") or {}
    qualities = [g.get("quality") if isinstance(g, dict) else g for g in gems.values()]
    qualities = [GEM_QUALITY[q] for q in qualities if isinstance(q, str) and q in GEM_QUALITY]
    row["gem_count"] = len(qualities)
    row["gem_quality"] = sum(qualities)
    row["gem_slots"] = len(gems.get("unlocked_slots") or [])

    for prefix in ("enchantments", "attributes", "runes"):
        for field, level in (extra.get(prefix) or {}).items():
            row[f"{prefix}.{field}"] = level
    for field, value in extra.items():
        if field not in IGNORED and isinstance(value, (int, float)):
            row[f"extra.{field}"] = value
        elif field.startswith("drill_part_") and isinstance(value, str):
            row[f"extra.{field}:{value}"] = 1
    for line in lore:
        stat = _STAT.match(line.strip())
        if stat:
            row.setdefault(f"stat.{stat.group(1)}", float(stat.group(2).replace(",", "")))
    return row


def _extract_chunk(chunk, keep=None):
    rows, failed = [], 0
    for blob in chunk:
        try:
            row = extract(decode_item(blob))
        except (ValueError, KeyError, IndexError, OSError, EOFError):
            row, failed = {"key": None}, failed + 1
        rows.append(row if keep is None else {k: v for k, v in row.items() if k in keep})
    return rows, failed


def _count_chunk(chunk):
    counts = Counter()
    for row in _extract_chunk(chunk)[0]:
        counts.update(row.keys())
    return counts


def _frame_chunk(chunk, keep):
    rows, failed = _extract_chunk(chunk, keep)
    frame = pd.DataFrame(rows).reindex(columns=sorted(keep))
    text = {"name", "key", "rarity", *CATEGORICAL}
    numeric = [c for c in frame if c not in text]
    frame[numeric] = frame[numeric].astype("float32")
    return frame, failed


def build(item_bytes: pa.ChunkedArray, min_share: float = 0.0002, workers: int | None = None):
    """Extract features for every item in parallel.

    Fields seen on fewer than `min_share` of a sample are left out. Returns the feature
    frame, in input order, and how many items could not be decoded (their key is null).
    """
    starts = range(0, len(item_bytes), 20_000)
    chunks = (item_bytes[i : i + 20_000].to_pylist() for i in starts)
    sample = item_bytes.take(pa.array(range(0, len(item_bytes), max(1, len(item_bytes) // 200_000)))).to_pylist()
    with ProcessPoolExecutor(workers) as pool:
        counts = Counter()
        for part in pool.map(_count_chunk, [sample[i::10] for i in range(10)]):
            counts.update(part)
        core = set(extract({}))
        keep = core | {k for k, n in counts.items() if n >= max(1, min_share * len(sample))}
        parts = list(pool.map(_frame_chunk, chunks, repeat(keep)))
    frame = pd.concat([p[0] for p in parts], ignore_index=True)
    return frame, sum(p[1] for p in parts)
