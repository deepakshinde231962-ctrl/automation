"""Retire every already-live episode that has no published receipt - in one pass.

Receipt-only selection cannot tell "never published" from "published before receipts existed". Thirteen
such ghosts queued ahead of the genuine episodes in sorted order and burned two full days (2026-12-24/25):
the factory retired one per slot, prepare kept rendering the next ghost. This reads the live channel
once, matches every receipt-less episode, writes a reconciled receipt for each hit (the same record the
guard writes), and reports which episodes are genuinely unpublished. Run via reconcile-receipts.yml.
"""
from __future__ import annotations

import json
import pathlib
import sys


def main() -> int:
    sys.path.insert(0, "scripts")
    sys.path.insert(0, "src")
    import channel_doctor_dupes as doc
    import duplicate_guard as dg

    approvals = pathlib.Path("approvals")
    published = {p.name[: -len(".published.json")] for p in approvals.glob("*.published.json")}

    episodes = []
    for f in sorted(pathlib.Path("episodes").glob("*/episode.json")):
        ep = json.loads(f.read_text(encoding="utf-8"))
        if str(ep.get("episode_id", "")) not in published:
            episodes.append(ep)

    print(f"episodes without a receipt: {len(episodes)}")
    videos = doc.all_uploads(doc.client())
    print(f"live public videos compared: {len(videos)}")

    retired, genuine = [], []
    for ep in episodes:
        hit = dg.already_published(ep, videos)
        if hit:
            dg._record_reconciled_receipt(ep, hit)
            retired.append({"episode_id": ep.get("episode_id"), "youtube_video_id": hit.get("id"),
                            "title": ep.get("title", "")[:80]})
            print(f"RETIRED {ep.get('episode_id')} -> already live as {hit.get('id')}")
        else:
            genuine.append({"episode_id": ep.get("episode_id"), "format": ep.get("format", ""),
                            "title": ep.get("title", "")[:80]})
            print(f"GENUINE {ep.get('episode_id')} ({ep.get('format', '')}) - not live, safe to publish")

    summary = {"retired": retired, "genuine": genuine}
    out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/reconcile_summary.json")
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nretired={len(retired)} genuine={len(genuine)} -> receipts written under approvals/ (caller commits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
