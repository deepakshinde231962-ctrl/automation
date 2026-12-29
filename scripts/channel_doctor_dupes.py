"""Read the live channel and say what is actually wrong with it.

The receipts in approvals/ record what this automation uploaded. They cannot see anything uploaded by
hand, by an earlier run that died before writing a receipt, or by a duplicate dispatch - which is exactly
where repeated uploads come from. So this asks YouTube directly and judges the channel on three things:

  duplicate   - the same episode sitting on the channel more than once
  underperforming - a video meaningfully below the channel's own median
  protected   - anything performing well, which must be left alone

Nothing here deletes or edits. It produces a verdict file that the workflows act on.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = pathlib.Path("/tmp/doctor")
OUT.mkdir(parents=True, exist_ok=True)

# A video is protected if it is at or above this share of the channel median views. The point is to make
# it hard to touch a winner by accident, which is what happened when optimisation ran over everything.
PROTECT_RATIO = 0.75
# A duplicate is only worth removing when it is clearly the weaker copy.
DUPE_VIEW_SLACK = 0.10


def client():
    from deep_explains.youtube_publisher import build_runtime_token_payload, build_youtube_client

    cred, tok = build_runtime_token_payload(
        credentials_json_str=os.environ["YOUTUBE_CREDENTIALS_JSON"],
        token_json_str=os.environ.get("YOUTUBE_TOKEN_JSON", ""),
        refresh_token_str=os.environ.get("REFRESH_TOKEN", ""),
    )
    cfg = ROOT / "config"
    cfg.mkdir(exist_ok=True)
    (cfg / "credentials.json").write_text(json.dumps(cred), encoding="utf-8")
    (cfg / "token.json").write_text(json.dumps(tok), encoding="utf-8")
    os.chmod(cfg / "credentials.json", 0o600)
    os.chmod(cfg / "token.json", 0o600)
    return build_youtube_client()


def all_uploads(y) -> list[dict]:
    """Every public video on the channel with its stats. Paginated; quota-cheap at 50 ids a call."""
    mine = y.channels().list(part="contentDetails", mine=True).execute()
    uploads = mine["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    vids: list[str] = []
    token = ""
    while True:
        pl = y.playlistItems().list(part="contentDetails", playlistId=uploads,
                                    maxResults=50, pageToken=token).execute()
        vids += [it["contentDetails"]["videoId"] for it in pl.get("items", [])]
        token = pl.get("nextPageToken", "")
        if not token:
            break

    out: list[dict] = []
    for i in range(0, len(vids), 50):
        chunk = vids[i:i + 50]
        resp = y.videos().list(part="snippet,statistics,status,contentDetails",
                               id=",".join(chunk)).execute()
        for v in resp.get("items", []):
            st = v.get("statistics") or {}
            out.append({
                "id": v["id"],
                "title": (v.get("snippet") or {}).get("title", ""),
                "description": (v.get("snippet") or {}).get("description", ""),
                "published_at": (v.get("snippet") or {}).get("publishedAt", ""),
                "tags": (v.get("snippet") or {}).get("tags", []),
                "privacy": (v.get("status") or {}).get("privacyStatus", ""),
                "publish_at": (v.get("status") or {}).get("publishAt", ""),
                "duration": (v.get("contentDetails") or {}).get("duration", ""),
                "views": int(st.get("viewCount", 0) or 0),
                "likes": int(st.get("likeCount", 0) or 0),
                "comments": int(st.get("commentCount", 0) or 0),
            })
    return out


def norm_title(title: str) -> str:
    """Reduce a title to what makes it that episode, ignoring decoration and ordering."""
    t = title.lower()
    t = re.sub(r"#\w+", " ", t)
    t = re.sub(r"[₹$%!?|—–\-–:,.()\[\]\"'“”‘’]", " ", t)
    t = re.sub(r"\b(shorts?|video|full|new|hindi|हिंदी)\b", " ", t)
    words = [w for w in t.split() if len(w) > 2]
    return " ".join(sorted(words))


def find_duplicates(videos: list[dict]) -> list[list[dict]]:
    """Group videos that are the same episode published more than once."""
    groups: dict[str, list[dict]] = {}
    for v in videos:
        if v["privacy"] != "public":
            continue
        key = norm_title(v["title"])
        if not key:
            continue
        groups.setdefault(key, []).append(v)
    return [sorted(g, key=lambda x: (-x["views"], x["published_at"])) for g in groups.values() if len(g) > 1]


def judge(videos: list[dict]) -> dict:
    public = [v for v in videos if v["privacy"] == "public"]
    views = [v["views"] for v in public] or [0]
    median = statistics.median(views)
    floor = max(1.0, median * PROTECT_RATIO)

    protected = [v for v in public if v["views"] >= floor]
    underperforming = [v for v in public if v["views"] < floor]

    dupes = find_duplicates(public)
    weak = []
    for group in dupes:
        keeper = group[0]  # highest views, earliest as tiebreak
        for v in group[1:]:
            # Only a clearly weaker copy is worth removing. Two copies pulling similar views are both
            # doing a job, and deleting one would throw away working traffic.
            if keeper["views"] > 0 and v["views"] <= keeper["views"] * (1 - DUPE_VIEW_SLACK):
                weak.append({"remove": v, "keep": keeper})

    return {
        "video_count": len(public),
        "median_views": median,
        "protect_floor": round(floor, 1),
        "protected": [{"id": v["id"], "title": v["title"], "views": v["views"]} for v in protected],
        "underperforming": [{"id": v["id"], "title": v["title"], "views": v["views"]} for v in underperforming],
        "duplicate_groups": [
            [{"id": v["id"], "title": v["title"], "views": v["views"], "published": v["published_at"]} for v in g]
            for g in dupes
        ],
        "removable": [
            {"id": w["remove"]["id"], "title": w["remove"]["title"], "views": w["remove"]["views"],
             "keep_id": w["keep"]["id"], "keep_views": w["keep"]["views"]}
            for w in weak
        ],
    }


def main() -> int:
    y = client()
    videos = all_uploads(y)
    verdict = judge(videos)
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "videos.json").write_text(json.dumps(videos, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"public videos : {verdict['video_count']}")
    print(f"median views  : {verdict['median_views']:.0f}")
    print(f"protect floor : {verdict['protect_floor']:.0f} views")
    print(f"PROTECTED     : {len(verdict['protected'])} videos (do not touch)")
    print(f"duplicate sets: {len(verdict['duplicate_groups'])}")
    print(f"removable     : {len(verdict['removable'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
