import json

import pandas as pd
import pyarrow as pa
import pytest
from helpers import item_bytes

from sbai.features import build, extract, parse_rarity
from sbai.nbt import decode_item


def test_decodes_characters_outside_the_bmp():
    item = decode_item(item_bytes({"id": "X"}, name="Fancy \U0001f5e1 Sword"))
    assert item["tag"]["display"]["Name"] == "Fancy \U0001f5e1 Sword"


@pytest.mark.parametrize("lore, rarity", [
    (["LEGENDARY SWORD"], "LEGENDARY"),
    (["a MYTHIC DUNGEON CHESTPLATE a"], "MYTHIC"),  # recombobulated
    (["SHINY LEGENDARY DUNGEON BOOTS"], "LEGENDARY"),
    (["a SHINY MYTHIC DUNGEON BOOTS a"], "MYTHIC"),
    (["VERY SPECIAL"], "VERY SPECIAL"),
    (["UNCOMMON"], "UNCOMMON"),
    (["ULTIMATE COSMETIC"], "ULTIMATE"),
    (["RARE and above Garden Visitors", "", "COMMON ACCESSORY"], "COMMON"),
    (["Legendary Treasure"], None),
    ([], None),
])
def test_rarity(lore, rarity):
    assert parse_rarity(lore) == rarity


def test_recombobulated_item():
    lore = ["§7Damage: §c+1,234", "§7Crit Chance: §c+5.5%", "§d§l§ka§r §d§lMYTHIC SWORD §d§l§ka"]
    row = extract(decode_item(item_bytes(
        {"id": "HYPERION", "rarity_upgrades": 1, "modifier": "heroic", "upgrade_level": 5,
         "enchantments": {"sharpness": 7, "ultimate_wise": 5}}, "§dHeroic Hyperion", lore)))
    assert (row["key"], row["rarity"], row["recombobulated"], row["stars"]) == ("HYPERION", "MYTHIC", 1, 5)
    assert row["stat.Damage"] == 1234 and row["stat.Crit Chance"] == 5.5
    assert row["enchantments.sharpness"] == 7 and row["ultimate_level"] == 5


def test_pet_details_are_kept():
    pet = {"type": "ENDER_DRAGON", "exp": 25353230.0, "tier": "LEGENDARY",
           "heldItem": "MINOS_RELIC", "candyUsed": 3, "skin": "BABY"}
    row = extract(decode_item(item_bytes(
        {"id": "PET", "petInfo": json.dumps(pet)}, "§7[Lvl 100] §6Ender Dragon", ["LEGENDARY"])))
    assert row["key"] == "PET:ENDER_DRAGON"
    assert (row["pet_level"], row["held_item"], row["pet_candy"], row["skin"]) == (100, "MINOS_RELIC", 3, "BABY")


def test_identifiers_do_not_become_features():
    row = extract(decode_item(item_bytes({"id": "X", "uuid": "abc", "timestamp": 5, "recipient_id": 9})))
    assert not any("uuid" in c or "timestamp" in c or "recipient" in c for c in row)


def test_build_keeps_row_order_when_an_item_is_corrupt():
    frame, failed = build(pa.chunked_array([[item_bytes({"id": "A"}), "not nbt", item_bytes({"id": "B"})]]), workers=1)
    assert failed == 1
    assert frame["key"].iloc[0] == "A" and pd.isna(frame["key"].iloc[1]) and frame["key"].iloc[2] == "B"
