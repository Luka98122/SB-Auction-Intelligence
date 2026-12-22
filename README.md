<a href="https://luka98122.com/projects/skyblock/"><img src="assets/banner.png" alt="SkyBlock Auction Intelligence: predicted against actual price for 30,000 real sales"></a>

<p align="center">
  <a href="https://luka98122.com/projects/skyblock/"><b>Play against the model</b></a> ·
  <a href="https://www.kaggle.com/datasets/luka98122/hypixel-skyblock-bin-auctions/data">Dataset</a> ·
  <a href="notebooks/explore.ipynb">Notebook</a>
</p>

Two copies of the same SkyBlock item can differ in price by a hundred times, depending on enchantments, stars, gems, pet level and more. This project collects every sale on the Hypixel auction house, decodes the items, and learns what each one is worth.

**On a day of sales it had never seen, half of its predictions were within 4.5% of the real price** (sales of 100k coins and up).

<a href="https://luka98122.com/projects/skyblock/"><img src="assets/game.png" alt="The web game: guess what an item sold for, then compare with the model" width="820"></a>

## Results

Trained on 25–30 April 2026, tuned on the next day, tested on the last day (1–2 May).

| Sales of 100k coins and up | Typical error | Within 10% | Within 25% | Log-RMSE |
|---|--:|--:|--:|--:|
| Original notebook's features¹ | 12.8% | 42% | 71% | 0.474 |
| Recent median of similar items | 5.6% | 63% | 83% | 0.414 |
| **This model** | **4.5%** | **69%** | **87%** | **0.340** |

"Typical error" is the median: half the predictions are closer than this.

<details>
<summary><b>Where it struggles</b></summary>

- **Cheap items.** Counting every sale, typical error is 5.4%. Below 10k coins, prices are close to arbitrary and no method here is useful.
- **Very expensive items.** Above 100m coins the recent median does slightly better than the model (3.3% against 3.7%).
- **Sales that aren't really sales.** The test day includes a Yeti Sword sold for 18 coins. Nothing about the item explains that.
- **Time.** The market moves. The model starts from recent prices, so it needs recent data; the published dataset covers eight days, with a four-hour gap on 1 May. A server has been collecting around the clock since 22 December 2026 for a longer one.

</details>

<sub>¹ The first version's features and settings, retrained on the same days with fewer, larger boosting steps (300) and without its price-direction constraints, so it could run on a CPU.</sub>

## How it works

```mermaid
flowchart LR
    A[Hypixel API] -->|every minute| B[scraper.py]
    B --> C[(MySQL)]
    C -->|every day| J[Discord recap]
    C -->|sbai export| D[Parquet]
    D --> E[Decode items]
    E --> F[Item features]
    E --> G[Market history]
    F --> H[LightGBM]
    G --> H
    H --> I[Price]
```

1. **Decode.** Each auction carries its item as base64, gzipped [NBT](https://minecraft.wiki/w/NBT_format). A small purpose-built parser reads all 1.06 million in about ten seconds on a laptop.
2. **Describe.** Items become about 300 features: enchantments, stars, reforge, gems, pet level and held item, and every stat in the description.
3. **Look up the market.** For each sale, find what the same item sold for before it, at three levels of similarity: same item, same variant, near-identical copy. Only sales that ended at least two minutes earlier count, so the model never sees the future.
4. **Adjust.** Gradient-boosted trees predict how far this item should sit from its recent market price.

## Try it

You need Python 3.11 or newer. On a Mac, LightGBM also needs `brew install libomp`.

```bash
git clone https://github.com/Luka98122/SB-Auction-Intelligence
cd SB-Auction-Intelligence
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
```

Download the [dataset](https://www.kaggle.com/datasets/luka98122/hypixel-skyblock-bin-auctions/data), put `sb_auctions_2026.parquet` in `data/`, and train. It needs about 17 GB of memory and no GPU, and took under two minutes on a 10-core laptop.

```bash
sbai train
```

Then price any item from its `item_bytes`, as the API returns them:

```console
$ sbai predict "H4sIAAAAAAAA..."
{
  "name": "God Potion",
  "rarity": "SPECIAL",
  "count": 1,
  "price": 1587281,
  "recent_median": 1588999,
  "similar_sales": 50,
  "as_of": "2026-05-02 20:44:25"
}
```

That one sold for 1,595,000. `sbai inspect` prints everything stored inside an item.

## Collect your own data

The scraper needs Docker, and no API key.

```bash
cp .env.example .env    # set your own passwords
./build.sh              # first run; use ./run.sh after that
```

Hypixel publishes the last minute of sales, then replaces it with the next minute's. Batches don't overlap, so a missed one is gone for good. The scraper follows Hypixel's own timestamps instead of a fixed timer, and records every batch it gets so gaps show up.

Expect very roughly 130,000 to 200,000 sales a day. The scraper pauses when the disk has less than `MIN_FREE_GB` left (20 by default).

| Command | What it does |
|---|---|
| `helper/peek.sh 20` | Show the latest 20 sales (add `random` for a random 20) |
| `helper/size.sh` | Show how many sales are stored and how much disk they use |
| `sbai export` | Copy the database to `data/` for training (`pip install -e ".[scraper]"` first, and load `.env` with `set -a; source .env`) |

To export from a different machine, set `DB_BIND=0.0.0.0` in the server's `.env` and `DB_HOST` on yours. If port 3306 is taken, change `DB_PORT`.

### Daily recap on Discord

Once a day, the scraper can post how it's doing: whether it's running, the share of minutes it caught, sales scraped, disk space left, coins traded, the biggest sale and the most sold items.

Create a webhook in Discord (channel settings, Integrations, Webhooks), then run this. It asks for the URL, saves it to `.env`, and posts a recap straight away as a test.

```bash
helper/set-webhook.sh
```

It posts at 08:00 UTC; set `RECAP_HOUR_UTC` to change that. To see one without posting it, run `docker compose exec recap python recap.py --print`.

### Live status

`curl localhost:7600` returns the scraper's status as JSON: health, sales per minute and per hour, missed minutes, the last day's totals and the latest sales. It has no login, so it only answers on the same machine.

## Project layout

```text
src/scraper.py       Polls the API and stores sales in MySQL
src/recap.py         Posts the daily Discord recap
src/status.py        Serves live status as JSON
src/sbai/
  nbt.py             Reads Minecraft's binary item format
  features.py        Turns an item into features
  history.py         Market prices as they were known at the time
  model.py           Training, evaluation and prediction
  export.py          MySQL to Parquet
notebooks/           A look at the data and the model's errors
web/                 The game at luka98122.com/projects/skyblock
tests/               Run with: pip install -e ".[dev]" && pytest
```

<sub>Not affiliated with Hypixel or Mojang.</sub>
