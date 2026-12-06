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
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "assets" / "scene_images"
CATALOG = OUT_DIR / "CATALOG.json"

# Topic -> the search phrase that actually returns usable editorial photos.
TOPIC_QUERIES = {
    "credit_card": "credit card payment india",
    "emi": "home loan document signing",
    "rent": "apartment keys handover",
    "salary": "indian office worker salary",
    "savings": "savings jar coins",
    "sip": "investment charts screen",
    "mutual_fund": "financial graphs monitor",
    "stock_market": "stock market screen india",
    "insurance": "hospital insurance paperwork",
    "tax": "tax documents calculator",
    "gold": "gold jewellery investment",
    "inflation": "grocery prices rising",
    "scam": "phone scam warning",
    "family_budget": "family kitchen budget planning",
    "retirement": "elderly couple savings",
    "startup": "small business owner shop",
    "education": "student studying books",
    "real_estate": "indian apartment building",
    "upi": "mobile payment qr code",
    "bank": "bank branch counter",
}

PER_PAGE = 3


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


def download(item: dict, index: int) -> str:
    name = f"stock_{item['topic']}_{index:02d}.jpg"
    dest = OUT_DIR / name
    req = urllib.request.Request(item["url"], headers={"User-Agent": "deep-explains-bot"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        dest.write_bytes(resp.read())
    return name


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--topics", default="", help="comma-separated topic keys (default: all missing)")
    args = ap.parse_args()

    pexels_key = (os.environ.get("PEXELS_API_KEY") or "").strip()
    unsplash_key = (os.environ.get("UNSPLASH_ACCESS_KEY") or "").strip()
    if not pexels_key and not unsplash_key:
        print("Neither PEXELS_API_KEY nor UNSPLASH_ACCESS_KEY is set.")
        print("Pexels: https://www.pexels.com/api/  (free, instant)")
        print("Unsplash: https://unsplash.com/developers  (free, 50 req/hour)")
        return 2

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
        try:
            items = pexels(topic, query, pexels_key) if pexels_key else unsplash(topic, query, unsplash_key)
        except urllib.error.HTTPError as exc:
            print(f"{topic}: HTTP {exc.code} {exc.reason}")
            continue
        except Exception as exc:
            print(f"{topic}: {str(exc)[:120]}")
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
            "query": query,
            "source": items[0]["source"],
            "files": files,
            "credits": [{"photographer": it["photographer"], "page": it["page"]} for it in items],
        }
        added += len(files)
        print(f"{topic}: +{len(files)} -> {files}")

    CATALOG.write_text(json.dumps(catalog, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nadded {added} photo(s); catalog now covers {len(catalog)} topics")
    return 0


if __name__ == "__main__":
    sys.exit(main())
