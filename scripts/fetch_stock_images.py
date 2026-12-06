#!/usr/bin/env python3
"""Pull topical stock photos from Pexels (or Unsplash) into assets/scene_images.

Why this exists: the renderer matches scenes to a curated catalog of 10 photos. Anything outside that
catalog falls back to a generic rupee shot, which is why unrelated episodes look the same. This script
grows the catalog on demand, keyed to the words the narration actually uses.

Usage:
    PEXELS_API_KEY=... python3 scripts/fetch_stock_images.py --topics credit-card,sip,tax
    UNSPLASH_ACCESS_KEY=... python3 scripts/fetch_stock_images.py --topics salary,budget

Photos are downloaded at 1920px wide, stored as JPEG, and recorded in
assets/scene_images/CATALOG.json so image_matching can score them without re-reading the API.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "assets" / "scene_images"
CATALOG = OUT_DIR / "CATALOG.json"

# Topic -> the search phrase that actually returns usable editorial photos.
TOPIC_QUERIES: dict[str, list[str]] = {
    "credit_card": ["credit card", "plastic card payment"],
    "emi": ["house keys", "home loan"],
    "rent": ["apartment building", "house keys"],
    "salary": ["indian rupees money", "office work desk"],
    "savings": ["coins jar", "money savings"],
    "sip": ["investment chart", "stock chart"],
    "mutual_fund": ["financial chart", "business graph"],
    "stock_market": ["stock market chart", "trading screen"],
    "insurance": ["hospital paperwork", "medical documents"],
    "tax": ["calculator documents", "tax form"],
    "gold": ["gold jewellery", "gold coins"],
    "inflation": ["grocery shopping", "vegetable market"],
    "scam": ["smartphone warning", "phone scam"],
    "family_budget": ["family kitchen", "family home"],
    "retirement": ["elderly couple", "pension money"],
    "startup": ["small shop owner", "business meeting"],
    "education": ["student books", "study desk"],
    "real_estate": ["apartment building india", "residential tower"],
    "upi": ["mobile payment", "qr code phone"],
    "bank": ["bank building", "bank counter"],
}

PER_PAGE = 2


def _get(url: str, headers: dict) -> dict:
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return json.loads(resp.read())


def pexels(topic: str, query: str, key: str) -> list[dict]:
    url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&per_page={PER_PAGE}&orientation=landscape"
    data = _get(url, {"Authorization": key})
    return [
        {
            "source": "pexels",
            "photo_id": p["id"],
            "photographer": p.get("photographer", ""),
            "page": p.get("url", ""),
            "url": p["src"]["large2x"],
            "topic": topic,
        }
        for p in data.get("photos", [])
    ]


def unsplash(topic: str, query: str, key: str) -> list[dict]:
    url = (
        "https://api.unsplash.com/search/photos"
        f"?query={urllib.parse.quote(query)}&per_page={PER_PAGE}&orientation=landscape"
    )
    data = _get(url, {"Authorization": f"Client-ID {key}"})
    return [
        {
            "source": "unsplash",
            "photo_id": p["id"],
            "photographer": (p.get("user") or {}).get("name", ""),
            "page": (p.get("links") or {}).get("html", ""),
            "url": (p.get("urls") or {}).get("regular", ""),
            "topic": topic,
        }
        for p in data.get("results", [])
    ]


def openverse(topic: str, query: str, _key: str = "") -> list[dict]:
    """Openverse - WordPress-run CC search. No API key, no signup."""
    url = (
        "https://api.openverse.org/v1/images/"
        f"?q={urllib.parse.quote(query)}&page_size={PER_PAGE}&license_type=all-cc"
        "&mature=false&size=large"
    )
    data = _get(url, {"User-Agent": "deep-explains-bot/1.0"})
    out = []
    for r in data.get("results", []):
        if not r.get("url"):
            continue
        out.append({
            "source": "openverse",
            "photo_id": r.get("id", ""),
            "photographer": r.get("creator") or "unknown",
            "page": r.get("foreign_landing_url") or "",
            "url": r["url"],
            "license": r.get("license", ""),
            "topic": topic,
        })
    return out[:PER_PAGE]


def wikimedia(topic: str, query: str, _key: str = "") -> list[dict]:
    """Wikimedia Commons - no API key. Editorial photos, attribution required (recorded)."""
    q = urllib.parse.quote(f"{query} filetype:bitmap")
    url = (
        "https://commons.wikimedia.org/w/api.php?action=query&format=json&origin=*"
        f"&generator=search&gsrsearch={q}&gsrnamespace=6&gsrlimit={PER_PAGE}"
        "&prop=imageinfo&iiprop=url|extmetadata|size&iiurlwidth=1920"
    )
    data = _get(url, {"User-Agent": "deep-explains-bot/1.0 (educational channel)"})
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        src = info.get("thumburl") or info.get("url")
        if not src or not str(src).lower().endswith((".jpg", ".jpeg", ".png")):
            continue
        meta = info.get("extmetadata") or {}
        out.append({
            "source": "wikimedia",
            "photo_id": str(page.get("pageid", "")),
            "photographer": (meta.get("Artist") or {}).get("value", "unknown"),
            "page": info.get("descriptionurl", ""),
            "url": src,
            "license": (meta.get("LicenseShortName") or {}).get("value", ""),
            "topic": topic,
        })
    return out[:PER_PAGE]


def pixabay(topic: str, query: str, key: str) -> list[dict]:
    """Pixabay - free key, instant. Used only when PIXABAY_API_KEY is present."""
    url = (
        f"https://pixabay.com/api/?key={key}&q={urllib.parse.quote(query)}"
        f"&image_type=photo&orientation=horizontal&per_page={PER_PAGE}&safesearch=true"
    )
    data = _get(url, {"User-Agent": "deep-explains-bot"})
    return [
        {
            "source": "pixabay",
            "photo_id": str(h.get("id", "")),
            "photographer": h.get("user", ""),
            "page": h.get("pageURL", ""),
            "url": h.get("largeImageURL") or h.get("webformatURL", ""),
            "license": "Pixabay License",
            "topic": topic,
        }
        for h in data.get("hits", [])
    ]

DELAY_BETWEEN_DOWNLOADS = 1.0  # Wikimedia returns 429 below roughly one request per second


def download(item: dict, index: int, attempt: int = 1) -> str:
    """Download one photo, backing off instead of dropping the topic on a 429."""
    name = f"stock_{item['topic']}_{index:02d}.jpg"
    dest = OUT_DIR / name
    if dest.exists() and dest.stat().st_size > 20_000:
        return name
    req = urllib.request.Request(
        item["url"],
        headers={"User-Agent": "deep-explains-bot/1.0 (educational Hindi finance channel)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            dest.write_bytes(resp.read())
        return name
    except urllib.error.HTTPError as exc:
        if exc.code == 429 and attempt <= 3:
            wait = 5 * attempt
            print(f"   429 throttled, waiting {wait}s (attempt {attempt})")
            time.sleep(wait)
            return download(item, index, attempt + 1)
        raise
    finally:
        time.sleep(DELAY_BETWEEN_DOWNLOADS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", default="", help="comma-separated topic keys (default: all missing)")
    args = ap.parse_args()

    pexels_key = (os.environ.get("PEXELS_API_KEY") or "").strip()
    unsplash_key = (os.environ.get("UNSPLASH_ACCESS_KEY") or "").strip()
    if not pexels_key and not unsplash_key:
        # No signup exists for Openverse or Wikimedia, so a keyless run is the normal path now.
        print("No API key set - using the keyless sources (Openverse, then Wikimedia Commons).")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    catalog: dict[str, dict] = {}
    if CATALOG.exists():
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))

    requested = [t.strip() for t in args.topics.split(",") if t.strip()] or list(TOPIC_QUERIES)
    added = 0
    for topic in requested:
        query = TOPIC_QUERIES.get(topic, topic.replace("_", " "))
        if topic in catalog and catalog[topic].get("files"):
            print(f"{topic}: already have {len(catalog[topic]['files'])}, skipping")
            continue
        items: list[dict] = []
        queries = TOPIC_QUERIES.get(topic) or [topic.replace("_", " ")]
        # Try every configured source in order, then the keyless ones. Pexels paused new key
        # issuance (Dec 2026) and Unsplash can gate apps, so the keyless path must work alone.
        chain = []
        if pexels_key:
            chain.append(("pexels", lambda q: pexels(topic, q, pexels_key)))
        if unsplash_key:
            chain.append(("unsplash", lambda q: unsplash(topic, q, unsplash_key)))
        pixabay_key = (os.environ.get("PIXABAY_API_KEY") or "").strip()
        if pixabay_key:
            chain.append(("pixabay", lambda q: pixabay(topic, q, pixabay_key)))
        chain.append(("openverse", lambda q: openverse(topic, q)))
        if os.environ.get("ALLOW_WIKIMEDIA") == "1":
            chain.append(("wikimedia", lambda q: wikimedia(topic, q)))

        for query in queries:
            if items:
                break
            q_used = query
            for name, fn in chain:
                try:
                    got = fn(q_used)
                except urllib.error.HTTPError as exc:
                    print(f"  {name}[{q_used}]: HTTP {exc.code}")
                    continue
                except Exception as exc:
                    print(f"  {name}[{q_used}]: {str(exc)[:100]}")
                    continue
                if got:
                    for g in got:
                        g["_query"] = q_used
                    items = got
                    print(f"  {name}[{q_used}]: {len(got)} result(s)")
                    break
            if not items:
                print(f"  no results for '{q_used}'")
        if not items:
            print(f"{topic}: nothing usable from any source")
            continue
        if not items:
            print(f"{topic}: no results")
            continue
        files = []
        for i, item in enumerate(items):
            try:
                files.append(download(item, i))
            except Exception as exc:
                print(f"  download failed: {str(exc)[:100]}")
        catalog[topic] = {
            "query": items[0].get("_query") or queries[0],
            "source": items[0]["source"],
            "files": files,
            "credits": [{"photographer": it["photographer"], "page": it["page"],
                         "license": it.get("license", ""), "source": it["source"]} for it in items],
        }
        added += len(files)
        print(f"{topic}: +{len(files)} -> {files}")

    CATALOG.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nadded {added} photo(s); catalog now covers {len(catalog)} topics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
