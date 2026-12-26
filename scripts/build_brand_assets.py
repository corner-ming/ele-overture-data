#!/usr/bin/env python3
"""Build a verified, crisp, CORS-friendly GitHub Pages CDN of Taiwan chain brand logos
(256x256 PNGs) + updated brands.json from chain_brands.tsv, resolving missing logos
via strict iTunes TW App Store matching and zh/en Wikipedia API fallbacks."""

import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from PIL import Image

BASE_CDN = "https://corner-ming.github.io/ele-overture-data/logos"
UA = "EleFoodPicker/1.4.0 (https://corner-ming.github.io/ele-releases/)"

# Curated verified sources for chains currently missing a crisp faviconV2 icon.
# Each entry may provide: domain (official website domain), itunes (tuple of (term, must_match_keywords)),
# wiki (tuple of (lang, title)), and/or direct_url.
EXTRA_SOURCES = {
    "8way": {"itunes": ("八方雲集", ("八方", "8way")), "domain": "8way.com.tw"},
    "mcd": {"itunes": ("麥當勞", ("麥當勞", "mcdonald")), "wiki": ("en", "McDonald's")},
    "bk": {"wiki": ("zh", "漢堡王"), "domain": "burgerking.com.tw"},
    "louisa": {"itunes": ("路易莎咖啡", ("路易莎", "louisa")), "wiki": ("zh", "路易莎咖啡")},
    "cama": {"itunes": ("cama café", ("cama",)), "domain": "camacafe.com"},
    "50lan": {"wiki": ("zh", "50嵐")},
    "chingshin": {"domain": "chingshin.tw", "itunes": ("清心福全", ("清心", "chingshin")), "wiki": ("zh", "清心福全")},
    "sushiro": {"itunes": ("台灣壽司郎", ("壽司郎", "sushiro")), "domain": "sushiro.com.tw"},
    "kurasushi": {"domain": "kurasushi.tw", "itunes": ("藏壽司", ("藏壽司", "kurasushi")), "wiki": ("zh", "藏壽司")},
    "wowprime": {"itunes": ("王品瘋美食", ("王品", "wowprime"))},
    "thaitown": {"itunes": ("wa10 瓦城", ("瓦城", "wa10"))},
    "napoli": {"wiki": ("zh", "拿坡里披薩·炸雞"), "itunes": ("三商i美食卡", ("三商",))},
    "tkk": {"wiki": ("zh", "頂呱呱"), "domain": "tkkinc.com.tw"},
    "jgssg": {"wiki": ("zh", "繼光香香雞"), "domain": "jgssg.com.tw"},
    "3s": {"itunes": ("三商i美食卡", ("三商",))},
    "tonkatsu": {"itunes": ("三商i美食卡", ("三商",))},
    "hilife": {"itunes": ("Hi-Life VIP", ("hi-life", "hilife", "萊爾富"))},
    "okmart": {"itunes": ("OKmart", ("okmart", "ok超商"))},
    "meetfresh": {"itunes": ("鮮芋仙", ("鮮芋仙", "meetfresh"))},
    "yannick": {"itunes": ("亞尼克隨享卡", ("亞尼克", "yannick"))},
    "muji": {"wiki": ("zh", "無印良品")},
    "innout": {"wiki": ("en", "In-N-Out_Burger")},
    "coldstone": {"wiki": ("en", "Cold_Stone_Creamery")},
    "dandan": {"wiki": ("zh", "丹丹漢堡"), "domain": "dandanburger.com"},
    "4way": {"domain": "yuloong.com.tw", "wiki": ("zh", "四海遊龍")},
    "tasty": {"wiki": ("zh", "西堤牛排")},
    "ichiran": {"wiki": ("zh", "一蘭")},
    "haidilao": {"itunes": ("Haidilao", ("haidilao", "海底撈")), "wiki": ("en", "Haidilao")},
    "coco": {"itunes": ("CoCo都可", ("都可", "coco茶"))},
    "wootea": {"itunes": ("五桐號", ("五桐", "wootea"))},
    "kanpai": {"itunes": ("KANPAI GO", ("kanpai", "乾杯"))},
    "12hotpot": {"itunes": ("王品瘋美食", ("王品",))},
    "giguo": {"itunes": ("王品瘋美食", ("王品",))},
    "21plus": {"itunes": ("21世紀", ("21", "世紀"))},
    "donutes": {"itunes": ("多那之", ("多那之", "donutes"))},
    "liangshehan": {"itunes": ("梁社漢", ("梁社漢", "八方"))},
    "hongya": {"itunes": ("弘爺漢堡", ("弘爺",))},
    "jsp": {"itunes": ("呷尚寶", ("呷尚寶", "jsp"))},
    "morningcall": {"itunes": ("晨間廚房", ("晨間",))},
    "suntungpao": {"itunes": ("孫東寶", ("孫東寶",))},
    "noblesteak": {"itunes": ("貴族世家", ("貴族",))},
    "myhomesteak": {"itunes": ("我家牛排", ("我家",))},
    "dubuhouse": {"itunes": ("豆府鐵粉卡", ("豆府", "涓豆腐"))},
    "nenechicken": {"itunes": ("NENE CHICKEN", ("nene",))},
    "tenren": {"itunes": ("天仁茗茶", ("天仁", "tenren"))},
    "hanlin": {"itunes": ("翰林茶館", ("翰林",))},
    "tarobobo": {"itunes": ("清原", ("清原", "tarobobo"))},
    "yakinikulike": {"wiki": ("ja", "焼肉ライク")},
    "ov_cometrue_coffee": {"itunes": ("成真咖啡", ("成真", "cometrue"))},
    "ov_umai": {"itunes": ("屋馬", ("屋馬", "umai"))},
    "ov_6owldoor": {"itunes": ("六扇門", ("六扇門",))},
    # Newly added 32 popular Taiwan chains
    "chunfunhow": {"domain": "chunfunhow.com", "itunes": ("春芳號", ("春芳號", "chun fun"))},
    "seventea": {"domain": "seven-tea.com", "itunes": ("七盞茶", ("七盞茶", "seventea"))},
    "mubai": {"domain": "mubai.com.tw", "itunes": ("沐白", ("沐白",))},
    "bayao": {"domain": "8yotea.com", "itunes": ("八曜和茶", ("八曜", "8yo"))},
    "teamagic": {"domain": "teamagic.com.tw", "itunes": ("茶の魔手", ("茶の魔手", "茶之魔手", "茶魔"))},
    "rosehouse": {"domain": "rosehouse.com.tw", "itunes": ("先喝道", ("先喝道", "古典玫瑰園"))},
    "unocha": {"domain": "unocha.com.tw", "itunes": ("烏弄", ("烏弄",))},
    "johnblacktea": {"domain": "johnblacktea.com"},
    "huada": {"domain": "huadamilktea.com", "wiki": ("zh", "樺達奶茶")},
    "ijysheng": {"domain": "ijysheng.com", "itunes": ("一之軒", ("一之軒", "ijysheng"))},
    "tiramisu_tw": {"domain": "tiramisu.com.tw", "itunes": ("提拉米蘇精緻蛋糕", ("提拉米蘇",))},
    "pbcafe": {"domain": "pbcafe.com.tw", "itunes": ("彼得好咖啡", ("彼得好", "pbcafe"))},
    "semuer": {"domain": "semuer.com.tw"},
    "mrmark": {"domain": "mrmark.com.tw", "itunes": ("馬可先生", ("馬可", "mrmark"))},
    "imei": {"domain": "imeifoods.com.tw", "wiki": ("zh", "義美食品")},
    "zhanlu": {"domain": "zhanlu.com.tw", "itunes": ("湛盧咖啡", ("湛盧",))},
    "hwroasters": {"domain": "hwroasters.com", "itunes": ("黑沃咖啡", ("黑沃", "hwroasters"))},
    "movenpick_tw": {"domain": "movenpick-cafe.com.tw", "itunes": ("莫凡彼", ("莫凡彼", "movenpick"))},
    "thaitai": {"domain": "thaitai.com.tw"},
    "sihaidoujiang": {"domain": "sihai.com.tw"},
    "yonghedoujiang": {"wiki": ("zh", "永和豆漿")},
    "twogchicken": {"domain": "2gchicken.com"},
    "laojing": {"domain": "laojing.com.tw", "itunes": ("老井", ("老井",))},
    "crun": {"domain": "crun.com.tw", "itunes": ("碳佐麻里", ("碳佐",))},
    "chanchi": {"domain": "chanchi.com.tw"},
    "syabuyo": {"domain": "syabuyo.com.tw"},
    "hanoktofu": {"domain": "hanoktofu.com.tw", "itunes": ("豆府鐵粉卡", ("豆府",))},
    "katsuya_tw": {"domain": "katsuya-taiwan.com"},
    "katsumasa": {"domain": "katsumasa.com.tw"},
    "tonchin": {"domain": "tonchin.com.tw"},
    "rakumenya": {"domain": "rakumenya.com.tw"},
    "grazie": {"domain": "grazie.com.tw", "itunes": ("雲雀", ("雲雀", "古拉爵"))},
}

BAD_WIKI_FILE_HINTS = (
    "commons-logo", "taiwan-icon", "wiki", "stub", "disambig", "ambox",
    "question_book", "edit-clear", "nuvola", "crystal_clear", "pictogram"
)


def fetch_bytes(url: str, timeout: float = 8.0) -> bytes | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            return resp.read(5 * 1024 * 1024)
    except Exception:
        return None


def fetch_json(url: str, timeout: float = 8.0):
    raw = fetch_bytes(url, timeout=timeout)
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return None


def lookup_domain_logo(domain: str) -> bytes | None:
    enc = urllib.parse.quote(f"https://{domain}", safe="")
    urls = (
        f"https://t2.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url={enc}&size=256",
        f"https://www.google.com/s2/favicons?domain={urllib.parse.quote(domain, safe='')}&sz=256",
    )
    for u in urls:
        raw = fetch_bytes(u, timeout=6.0)
        if raw:
            try:
                im = Image.open(io.BytesIO(raw))
                if min(im.size) >= 64:
                    return raw
            except Exception:
                continue
    return None


def lookup_itunes_logo(term: str, must_match: tuple[str, ...]) -> str | None:
    enc = urllib.parse.quote(term)
    url = f"https://itunes.apple.com/search?term={enc}&country=tw&entity=software&limit=6"
    data = fetch_json(url)
    if not data:
        return None
    for item in data.get("results", []):
        name = f"{item.get('trackName', '')} {item.get('sellerName', '')}".lower()
        if any(k.lower() in name for k in must_match):
            art = item.get("artworkUrl512") or item.get("artworkUrl100")
            if art:
                return art
    return None


def lookup_wiki_logo(lang: str, title: str) -> str | None:
    enc = urllib.parse.quote(title)
    api = (
        f"https://{lang}.wikipedia.org/w/api.php?action=query&titles={enc}"
        "&redirects=1&prop=pageimages|images&pithumbsize=512&format=json"
    )
    data = fetch_json(api)
    if not data:
        return None
    pages = data.get("query", {}).get("pages", {})
    for page in pages.values():
        # Prefer explicit logo files inside page.images first
        images = page.get("images") or []
        logo_candidates = [
            im.get("title", "")
            for im in images
            if re.search(r"logo|mark|emblem", im.get("title", ""), re.I)
            and not any(bad in im.get("title", "").lower() for bad in BAD_WIKI_FILE_HINTS)
        ]
        for file_title in logo_candidates[:2]:
            ft_enc = urllib.parse.quote(file_title)
            ii_url = (
                f"https://{lang}.wikipedia.org/w/api.php?action=query&titles={ft_enc}"
                "&prop=imageinfo&iiprop=url&iiurlwidth=512&format=json"
            )
            ii = fetch_json(ii_url)
            if ii:
                for ip in ii.get("query", {}).get("pages", {}).values():
                    info = (ip.get("imageinfo") or [{}])[0]
                    src = info.get("thumburl") or info.get("url")
                    if src and not src.lower().endswith(".svg"):
                        return src
        thumb = (page.get("thumbnail") or {}).get("source")
        if thumb and not any(bad in thumb.lower() for bad in BAD_WIKI_FILE_HINTS):
            return thumb
    return None


def save_normalized_png(img_bytes: bytes, dest_path: str) -> bool:
    try:
        img = Image.open(io.BytesIO(img_bytes))
        w, h = img.size
        if min(w, h) < 64:
            return False
        img = img.convert("RGBA")
        # Resize cleanly while preserving aspect ratio
        if max(w, h) > 256:
            img.thumbnail((256, 256), Image.Resampling.LANCZOS)
        # Skip nearly empty / solid 1-color images
        extrema = img.getextrema()
        if all(lo == hi for lo, hi in extrema[:3]):
            return False
        img.save(dest_path, format="PNG", optimize=True)
        return True
    except Exception:
        return False


def process_brand(brand: dict, out_dir: str) -> tuple[dict, str]:
    bid = brand["id"]
    dest = os.path.join(out_dir, f"{bid}.png")
    candidates: list[tuple[str, str]] = []

    extra = EXTRA_SOURCES.get(bid)
    if extra:
        if "direct_url" in extra:
            candidates.append(("direct", extra["direct_url"]))
        if "itunes" in extra:
            candidates.append(("itunes", extra["itunes"]))
        if "domain" in extra:
            candidates.append(("domain", extra["domain"]))
        if "wiki" in extra:
            candidates.append(("wiki", extra["wiki"]))

    if brand["logoUrl"]:
        candidates.append(("existing", brand["logoUrl"]))

    for kind, spec in candidates:
        if kind == "domain":
            raw = lookup_domain_logo(spec)
            if raw and save_normalized_png(raw, dest):
                return ({**brand, "resolvedLogoUrl": f"{BASE_CDN}/{bid}.png"}, kind)
            continue
        url = None
        if kind in ("direct", "existing"):
            url = spec
        elif kind == "itunes":
            term, must_match = spec
            url = lookup_itunes_logo(term, must_match)
        elif kind == "wiki":
            lang, title = spec
            url = lookup_wiki_logo(lang, title)

        if not url:
            continue
        raw = fetch_bytes(url, timeout=8.0)
        if raw and save_normalized_png(raw, dest):
            return ({**brand, "resolvedLogoUrl": f"{BASE_CDN}/{bid}.png"}, kind)

    return ({**brand, "resolvedLogoUrl": None}, "none")


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: build_brand_assets.py <chain_brands.tsv> <out_logos_dir>", file=sys.stderr)
        sys.exit(1)

    tsv_path, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)

    brands: list[dict] = []
    with open(tsv_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            bid = parts[0].strip()
            kws = [k.strip().lower() for k in parts[1].split("|") if k.strip()]
            if not bid or not kws:
                continue
            mono = parts[2].strip() or kws[0]
            bg = parts[3].strip().upper().replace("0XFF", "#").replace("0X", "#")
            fg = parts[4].strip().upper().replace("0XFF", "#").replace("0X", "#")
            logo = parts[5].strip() if len(parts) >= 6 else ""
            if not logo.startswith("https://"):
                logo = ""
            brands.append({"id": bid, "keywords": kws, "monogram": mono, "bg": bg, "fg": fg, "logoUrl": logo})

    results_by_id: dict[str, dict] = {}
    stats: dict[str, int] = {"existing": 0, "itunes": 0, "domain": 0, "wiki": 0, "direct": 0, "none": 0}

    with ThreadPoolExecutor(max_workers=16) as pool:
        futs = [pool.submit(process_brand, b, out_dir) for b in brands]
        for fut in as_completed(futs):
            res, src = fut.result()
            results_by_id[res["id"]] = res
            stats[src] = stats.get(src, 0) + 1

    ordered_json = []
    resolved_ids = []
    for b in brands:
        r = results_by_id[b["id"]]
        url = r["resolvedLogoUrl"]
        if url:
            resolved_ids.append(b["id"])
        ordered_json.append([b["id"], b["keywords"], b["monogram"], b["bg"], b["fg"], url])

    with open(os.path.join(out_dir, "brands.json"), "w", encoding="utf-8") as bf:
        json.dump(ordered_json, bf, ensure_ascii=False, separators=(",", ":"))

    summary = {
        "totalBrands": len(brands),
        "resolvedLogos": len(resolved_ids),
        "stats": stats,
        "baseUrl": BASE_CDN,
        "resolvedIds": sorted(resolved_ids),
    }
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as sf:
        json.dump(summary, sf, ensure_ascii=False, indent=2)

    print(f"Brand CDN built: {len(resolved_ids)}/{len(brands)} logos resolved | stats={stats}")


if __name__ == "__main__":
    main()
