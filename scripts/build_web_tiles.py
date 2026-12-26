#!/usr/bin/env python3
"""Bucket Overture Taiwan food JSONL into lightweight 0.05-degree spatial JSON tiles
for zero-server browser queries on GitHub Pages. Optionally pre-crawls og:image cover
photos for high-confidence restaurants that publish official websites / booking pages."""

import json
import math
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

GRID_SCALE = 20  # 1 / 20 = 0.05 deg (~5.5 km lat x ~5.0 km lng in Taiwan)
MAX_CRAWL_VENUES = 10000
MAX_CRAWL_SECONDS = 240.0
MAX_HEAD_BYTES = 48 * 1024

EXCLUDED_CATEGORIES = (
    "bed_and_breakfast", "hotel", "motel", "hostel", "lodging", "resort",
    "campground", "guesthouse", "vacation_rental", "public_plaza", "public_utility",
    "public_transit", "bus_station", "train_station",
    "wholesaler", "eyewear", "optician", "electronics", "computer", "beauty",
    "salon", "hospital", "clinic", "school", "church", "temple", "museum",
    "real_estate", "bank", "gas_station", "parking",
    "internet_cafe", "cyber_cafe", "gaming_cafe", "karaoke", "ktv",
    "liquor_store", "wine_shop", "supermarket", "grocery",
)

LODGING_NAME_KEYWORDS = (
    "民宿", "旅店", "旅館", "商旅", "賓館", "汽車旅館", "大飯店",
)

STUB_NAME_RE = re.compile(r"^(?:台北|新北|大安|信義|台中|高雄)?[\u4e00-\u9fff]{1,2}店$")

EXPLICIT_FOOD_HINTS = (
    "restaurant", "cafe", "coffee", "bakery", "bar", "tea", "bistro", "buffet", "dining",
)

PRIORITY_BOOKING_HOSTS = (
    "inline.app", "ichefpos.com", "oddle.me", "eztable.com",
    "shoplineapp.com", "opentable", "ocard.co", "eats365",
)

BLOCKED_HOSTS = (
    "facebook.com", "fb.com", "instagram.com", "lin.ee", "line.me",
    "google.com", "goo.gl", "maps.app.goo.gl", "twitter.com", "x.com",
    "tiktok.com", "youtube.com", "youtu.be", "ubereats.com", "foodpanda.com",
    "linktr.ee", "threads.net",
    "wretch.cc", "pixnet.net", "blogspot.com", "yahoo.com", "wordpress.com",
    "tumblr.com", "wixsite.com",
)

BAD_IMAGE_HINTS = (
    ".svg", ".ico", "favicon", "sprite", "spacer", "blank.", "1x1", "pixel",
    "logo_default", "yahoo_default", "default_logo", "no-image", "noimage",
    "placeholder", "avatar",
)

META_TAG_RE = re.compile(r"<meta\b[^>]*>", re.I | re.S)
ATTR_PROP_RE = re.compile(r"""(?:property|name)\s*=\s*["'](og:image|og:image:secure_url|twitter:image)["']""", re.I)
ATTR_CONTENT_RE = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.I)


def is_excluded_non_food(name: str, category: str, taxonomy: str) -> bool:
    name_s = name.strip()
    if len(name_s) <= 1 or STUB_NAME_RE.match(name_s):
        return True
    name_l = name_s.lower()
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


def is_eligible_website(url: str) -> bool:
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return False
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
    except Exception:
        return False
    if not host:
        return False
    return not any(host == b or host.endswith("." + b) for b in BLOCKED_HOSTS)


def fetch_og_image(url: str) -> str | None:
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 EleFoodPicker/1.3.4",
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5",
            },
        )
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and "html" not in ctype and "xml" not in ctype:
                return None
            html = resp.read(MAX_HEAD_BYTES).decode("utf-8", errors="ignore")
            final_url = resp.geturl()
    except Exception:
        return None

    fallback_sec = None
    fallback_tw = None
    for m in META_TAG_RE.finditer(html):
        tag = m.group(0)
        pm = ATTR_PROP_RE.search(tag)
        if not pm:
            continue
        cm = ATTR_CONTENT_RE.search(tag)
        if not cm:
            continue
        raw = cm.group(1).strip().replace("&amp;", "&")
        if not raw:
            continue
        abs_url = urllib.parse.urljoin(final_url, raw)
        low = abs_url.lower()
        if not (low.startswith("https://") or low.startswith("http://")):
            continue
        if any(bad in low for bad in BAD_IMAGE_HINTS):
            continue
        prop = pm.group(1).lower()
        if prop == "og:image":
            return abs_url
        if prop == "og:image:secure_url" and not fallback_sec:
            fallback_sec = abs_url
        elif prop == "twitter:image" and not fallback_tw:
            fallback_tw = abs_url
    return fallback_sec or fallback_tw


def crawl_website_photos(website_urls: list[str]) -> dict[str, str]:
    unique = list(dict.fromkeys(website_urls))[:MAX_CRAWL_VENUES]
    results: dict[str, str] = {}
    if not unique:
        return results

    deadline = time.monotonic() + MAX_CRAWL_SECONDS
    with ThreadPoolExecutor(max_workers=48) as pool:
        futs = {pool.submit(fetch_og_image, u): u for u in unique}
        for fut in as_completed(futs):
            if time.monotonic() >= deadline:
                break
            u = futs[fut]
            try:
                img = fut.result(timeout=0.5)
                if img:
                    results[u] = img
            except Exception:
                continue
    return results


def main() -> None:
    if len(sys.argv) < 4:
        print("Usage: build_web_tiles.py <input.jsonl> <out_pages_dir> <release_id> [--crawl-photos]", file=sys.stderr)
        sys.exit(1)

    input_path, out_dir, release_id = sys.argv[1], sys.argv[2], sys.argv[3]
    do_crawl = "--crawl-photos" in sys.argv[4:]
    tiles_dir = os.path.join(out_dir, "tiles")
    os.makedirs(tiles_dir, exist_ok=True)

    buckets: dict[str, list[tuple[float, str, list]]] = defaultdict(list)
    crawl_candidates: list[tuple[float, str]] = []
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

            if do_crawl and conf >= 0.55 and is_eligible_website(website):
                web_l = website.lower()
                is_booking = any(h in web_l for h in PRIORITY_BOOKING_HOSTS)
                priority_key = (0 if is_booking else 1, -conf)
                crawl_candidates.append((priority_key, website))

            key = f"{math.floor(lat_f * GRID_SCALE)}_{math.floor(lng_f * GRID_SCALE)}"
            record = [rid, name, cat, tax, round(lat_f, 5), round(lng_f, 5), full_addr, phone, website, ""]
            buckets[key].append((-conf, name, record))
            kept += 1

    photo_map: dict[str, str] = {}
    if do_crawl and crawl_candidates:
        crawl_candidates.sort(key=lambda t: t[0])
        top_sites = [u for _, u in crawl_candidates]
        photo_map = crawl_website_photos(top_sites)
        print(f"Pre-crawled {len(photo_map)} real og:image cover photos from {min(len(set(top_sites)), MAX_CRAWL_VENUES)} sites")

    tile_keys = sorted(buckets.keys())
    photos_attached = 0
    for key in tile_keys:
        items = buckets[key]
        items.sort(key=lambda t: (t[0], t[1]))
        payload = []
        for _, _, rec in items:
            web = rec[8]
            if web and web in photo_map:
                rec[9] = photo_map[web]
                photos_attached += 1
            while len(rec) > 6 and rec[-1] == "":
                rec.pop()
            payload.append(rec)
        tile_path = os.path.join(tiles_dir, f"{key}.json")
        with open(tile_path, "w", encoding="utf-8") as tf:
            json.dump(payload, tf, ensure_ascii=False, separators=(",", ":"))

    index_data = {
        "release": release_id,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "rowCount": kept,
        "gridScale": GRID_SCALE,
        "tileCount": len(tile_keys),
        "photosCount": photos_attached,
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
            '<title>Ele Overture Taiwan Tiles & Brand Logos</title></head><body>'
            '<p>《餓了》Overture Taiwan Spatial Tiles &amp; Brand Logos CDN — '
            '<a href="https://corner-ming.github.io/ele-releases/app/">Open Web App</a></p>'
            '</body></html>'
        )

    print(f"Built {len(tile_keys)} tiles with {kept} places ({photos_attached} pre-crawled photos) for release {release_id}")


if __name__ == "__main__":
    main()
