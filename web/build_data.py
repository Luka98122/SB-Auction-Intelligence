"""Pick the sales for the web game from the test day the model never trained on.

    python web/build_data.py data/sb_auctions_2026.parquet models/latest

One random sale each of randomly chosen kinds of item. The choice never looks at how well
the model did. Player names and ids are left out.
"""

import json
import re
import sys
from pathlib import Path

import pandas as pd

from sbai.features import parse_rarity
from sbai.nbt import decode_item, strip_formatting

ITEMS = 400
# Gifts, editioned items and signed cakes name the players involved.
PERSONAL = re.compile(r"\[(?:MVP|VIP|YOUTUBE|ADMIN|GM)|^(?:From|To|Owner|By|Winner|Given|Signed|Obtained by|Originally)\b|Edition|'s soul", re.I)
PERSONAL_FIELDS = {"recipient_name", "recipient_id", "cake_owner", "spawnedFor", "player", "leaderboard_player"}


def main(dataset: str, model_dir: str):
    tested = pd.read_parquet(Path(model_dir) / "test_predictions.parquet")
    blobs = pd.read_parquet(dataset, columns=["auction_uuid", "item_bytes"]).set_index("auction_uuid")["item_bytes"]
    pool = tested[(tested["actual"] >= 100_000) & (tested["actual"] <= 5e9)]
    pool = pool.sample(frac=1, random_state=7).drop_duplicates("key")

    items = []
    for sale in pool.itertuples():
        item = decode_item(blobs[sale.auction_uuid])
        extra, display = item["tag"]["ExtraAttributes"], item["tag"]["display"]
        lore = display.get("Lore", [])
        if PERSONAL_FIELDS & set(extra) or any(PERSONAL.search(strip_formatting(line).strip()) for line in lore):
            continue
        if not 3 <= len(lore) <= 45:
            continue
        items.append({
            "name": display["Name"], "lore": lore, "count": item.get("Count", 1),
            "rarity": parse_rarity([strip_formatting(line) for line in lore]),
            "sold": round(sale.actual), "model": round(sale.predicted), "recent": round(sale.market),
        })
        if len(items) == ITEMS:
            break

    out = Path(__file__).parent / "site" / "items.json"
    out.write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":")))
    print(f"{len(items)} items, {out.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
