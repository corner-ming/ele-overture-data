#!/usr/bin/env python3
"""Bucket Overture Taiwan food JSONL into lightweight 0.05-degree spatial JSON tiles
for zero-server browser queries on GitHub Pages."""

import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

GRID_SCALE = 20  # 1 / 20 = 0.05 deg (~5.5 km lat x ~5.0 km lng in Taiwan)

EXCLUDED_CATEGORIES = (
    "bed_and_breakfast", "hotel", "motel", "hostel", "lodging", "resort",
    "campground", "guesthouse", "vacation_rental", "public_plaza", "public_utility",
    "wholesaler", "eyewear", "optician", "electronics", "computer", "beauty",
    "salon", "hospital", "clinic", "school", "church", "temple", "museum",
    "real_estate", "bank", "gas_station", "parking",
    "internet_cafe", "cyber_cafe", "gaming_cafe", "karaoke", "ktv",
    "liquor_store", "wine_shop", "supermarket", "grocery",
)

LODGING_NAME_KEYWORDS = (
    "民宿", "旅店", "旅館", "商旅", "賓館", "汽車旅館", "大飯店",
)

EXPLICIT_FOOD_HINTS = (
    "restaurant", "cafe", "coffee", "bakery", "bar", "tea", "bistro", "buffet", "dining",
)


def is_excluded_non_food(name: str, category: str, taxonomy: str) -> bool:
    name_l = name.lower()
    cat_l = category.lower()
    tax_l = taxonomy.lower()
    combined = f"{cat_l} {tax_l}"
    if any(k in combined for k in EXCLUDED_CATEGORIES):
        if "cafe" in name_l or "咖啡" in name_l or "餐廳" in name_l:
            if any(bad in combined for bad in ("internet_cafe", "cyber_cafe", "gaming_cafe")):
                return True
        else:
            return True
    if any(k in name_l for k in LODGING_NAME_KEYWORDS):
        if not any(h in combined for h in EXPLICIT_FOOD_HINTS):
            return True
    return False


def main() -> None:
    if len(sys.argv) < 4:
        print("Usage: build_web_tiles.py <input.jsonl> <out_pages_dir> <release_id>", file=sys.stderr)
        sys.exit(1)

    input_path, out_dir, release_id = sys.argv[1], sys.argv[2], sys.argv[3]
    tiles_dir = os.path.join(out_dir, "tiles")
    os.makedirs(tiles_dir, exist_ok=True)

    buckets: dict[str, list[tuple[float, str, list]]] = defaultdict(list)
    kept = 0

    with open(input_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                row = json.loads(raw_line)
            except Exception:
                continue

            rid = (row.get("id") or "").strip()
            name = (row.get("name") or "").strip()
            lat = row.get("lat")
            lng = row.get("lng")
            if not rid or not name or lat is None or lng is None:
                continue

            try:
                lat_f = float(lat)
                lng_f = float(lng)
            except Exception:
                continue

            cat = (row.get("category") or "").strip()
            tax = (row.get("taxonomy") or "").strip()
            if is_excluded_non_food(name, cat, tax):
                continue

            conf = float(row.get("confidence") or 0.0)
            city = (row.get("city") or "").strip()
            addr = (row.get("address") or "").strip()
            full_addr = " ".join(p for p in (city, addr) if p)
            phone = (row.get("phone") or "").strip()
            website = (row.get("website") or "").strip()

            key = f"{math.floor(lat_f * GRID_SCALE)}_{math.floor(lng_f * GRID_SCALE)}"
            # Trim trailing empty strings to keep tile payloads tiny
            record = [rid, name, cat, tax, round(lat_f, 5), round(lng_f, 5), full_addr, phone, website]
            while len(record) > 6 and record[-1] == "":
                record.pop()

            buckets[key].append((-conf, name, record))
            kept += 1

    tile_keys = sorted(buckets.keys())
    for key in tile_keys:
        items = buckets[key]
        items.sort(key=lambda t: (t[0], t[1]))
        payload = [t[2] for t in items]
        tile_path = os.path.join(tiles_dir, f"{key}.json")
        with open(tile_path, "w", encoding="utf-8") as tf:
            json.dump(payload, tf, ensure_ascii=False, separators=(",", ":"))

    index_data = {
        "release": release_id,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rowCount": kept,
        "gridScale": GRID_SCALE,
        "tileCount": len(tile_keys),
        "tiles": tile_keys,
    }
    with open(os.path.join(tiles_dir, "index.json"), "w", encoding="utf-8") as idx_f:
        json.dump(index_data, idx_f, ensure_ascii=False, separators=(",", ":"))

    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8") as nj:
        nj.write("")

    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as html_f:
        html_f.write(
            '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">'
            '<meta http-equiv="refresh" content="0;url=https://corner-ming.github.io/ele-releases/app/">'
            '<title>Ele Overture Taiwan Tiles</title></head><body>'
            '<p>《餓了》Overture Taiwan Spatial Tiles — '
            '<a href="https://corner-ming.github.io/ele-releases/app/">Open Web App</a></p>'
            '</body></html>'
        )

    print(f"Built {len(tile_keys)} tiles with {kept} places for release {release_id}")


if __name__ == "__main__":
    main()
