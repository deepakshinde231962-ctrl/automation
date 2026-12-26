"""Run the duplicate guard and print exactly what it saw, so a block is never a mystery.

The guard is useful, but a decision without evidence is not debuggable: when it blocked a brand-new health
insurance episode the log said only 'BLOCKED'. This prints the target, every live video it compared against,
and which comparison fired - so the verdict can be argued with.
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

    episode_id = sys.argv[1] if len(sys.argv) > 1 else ""
    spec_path = pathlib.Path("episodes") / episode_id / "episode.json"
    if not spec_path.exists():
        print(f"no spec: {spec_path}")
        return 0
    ep = json.loads(spec_path.read_text(encoding="utf-8"))

    print("=" * 70)
    print(f"target episode : {ep.get('episode_id')}")
    print(f"target title   : {ep.get('title')}")
    print(f"title words    : {sorted(dg.content_words(ep.get('title', '')))}")
    print("=" * 70)

    try:
        videos = doc.all_uploads(doc.client())
    except BaseException as exc:
        print(f"could not read the channel: {type(exc).__name__}: {str(exc)[:200]}")
        print("-> guard would ALLOW (cannot prove a duplicate)")
        return 0

    print(f"live videos compared: {len(videos)}\n")
    hit = None
    exact = []
    for v in videos:
        if v.get("privacy") != "public":
            continue
        if dg.norm(ep.get("title", "")) and dg.norm(ep.get("title", "")) == dg.norm(v.get("title", "")):
            exact.append(v)
            print(f"EXACT_MATCH {v['id']}  {v['title'][:70]}")
        same = dg.titles_match(ep.get("title", ""), v.get("title", ""))
        if same:
            hit = v
            print(f"  MATCH  {v['id']}  {v['title'][:60]}")
            print(f"         words: {sorted(dg.content_words(v.get('title','')))}")
    if not hit:
        print("  no title matched any live video")
    print()
    if exact:
        # Retire this episode properly: without a receipt, selection keeps re-offering it forever -
        # prepare renders it, the gate blocks it, the watchdog re-fires the same asset, and the day
        # ends with nothing published (2026-12-24/25). The receipt is committed by the caller.
        dg._record_reconciled_receipt(ep, exact[0])
    print(f"exact title matches: {len(exact)}")
    print("VERDICT:", f"BLOCK (duplicate of {hit['id']})" if hit else "ALLOW")
    return 1 if hit else 0


if __name__ == "__main__":
    raise SystemExit(main())
