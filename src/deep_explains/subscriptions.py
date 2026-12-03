"""Subscription hygiene: keep the channel's own niche subscriptions, drop the rest.

The channel's recommended-video signal is polluted when the owner's account follows unrelated
creators (devotional, entertainment, gaming). YouTube tests finance uploads on those audiences,
click-through dies, and impressions stop. This module unsubscribes from everything except an
explicit keep-list.
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

# Only these channels survive the cleanup. An explicit allow-list (not a block-list) is used on
# purpose: an irreversible unsubscribe should never depend on guessing which titles are "fine".
DEFAULT_KEEP_TITLES = ("kaal chakra",)


def _norm(text: str) -> str:
    """Normalize a title for matching.

    Many Hindi channels style their names with Unicode "fancy" letters, e.g. `𝐊𝐚𝐚𝐥 𝐂𝐡𝐚𝐤𝐫𝐚☸️`.
    Those mathematical bold characters are NOT the ASCII letters, so `"kaal chakra" in title`
    quietly fails and a keep-list entry would be unsubscribed by mistake. NFKC folds them back to
    plain letters; combining marks and emoji are dropped too.
    """
    folded = unicodedata.normalize("NFKC", str(text or "")).casefold()
    # strip emoji / pictographs / symbols (☸️  🔥  😂) and separators
    cleaned = "".join(
        ch if (ch.isalnum() or ch.isspace()) else " "
        for ch in folded
        if not unicodedata.category(ch).startswith(("So", "Sk", "Mn", "Cf"))
    )
    return " ".join(cleaned.split())


def is_protected(title: str, keep_titles: list[str] | tuple[str, ...] = DEFAULT_KEEP_TITLES) -> bool:
    """True when a channel title matches the keep-list (accent/spacing/case tolerant)."""
    t = _norm(title)
    if not t:
        return False
    return any(_norm(k) and _norm(k) in t for k in keep_titles)


def list_subscriptions(youtube: Any, max_results: int = 500) -> list[dict[str, str]]:
    """Return every subscribed channel as {subscription_id, channel_id, title}."""
    subs: list[dict[str, str]] = []
    page_token: str | None = None
    while len(subs) < max_results:
        resp = (
            youtube.subscriptions()
            .list(part="snippet", mine=True, maxResults=50, pageToken=page_token)
            .execute()
        )
        for item in resp.get("items", []):
            snip = item.get("snippet", {})
            subs.append(
                {
                    "subscription_id": str(item.get("id", "")),
                    "channel_id": str(snip.get("resourceId", {}).get("channelId", "")),
                    "title": str(snip.get("title", "")),
                }
            )
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return subs


def unsubscribe_all_except(
    youtube: Any,
    keep_titles: list[str] | tuple[str, ...] = DEFAULT_KEEP_TITLES,
    execute: bool = False,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Unsubscribe from every channel except the keep-list. Dry-run unless execute=True."""
    subs = list_subscriptions(youtube)
    kept: list[dict[str, str]] = []
    removed: list[dict[str, str]] = []
    failed: list[str] = []

    for sub in subs:
        if is_protected(sub["title"], keep_titles):
            kept.append(sub)
            continue
        if execute:
            try:
                youtube.subscriptions().delete(id=sub["subscription_id"]).execute()
                removed.append(sub)
            except Exception as exc:
                failed.append(f"{sub['title']} ({sub['subscription_id']}): {str(exc)[:160]}")
        else:
            removed.append(sub)

    report = {
        "status": "executed" if execute else "dry_run",
        "keep_titles": list(keep_titles),
        "total_subscriptions": len(subs),
        "kept": kept,
        "removed": removed,
        "removed_count": len(removed),
        "failed": failed,
    }
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report
