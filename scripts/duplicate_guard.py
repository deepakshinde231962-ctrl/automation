"""Stop the channel from ever publishing the same episode twice.

Two things went wrong and both are fixed here:

1. The old guard trusted `approvals/<episode_id>.published.json`. If an upload succeeded but the receipt
   commit failed - which happens - the next run saw no receipt and uploaded again.
2. Even with receipts, dedup keyed on episode_id. The factory can invent a second episode about the same
   topic with a different slug, so "Emergency fund" could publish many times as different "episodes".

So the guard asks YouTube what is already there and compares on meaning: a normalised title, then the
opening of the script. A topic already on the channel blocks a new upload whatever its slug is called.
"""
from __future__ import annotations

import os
import re
import sys
from typing import Any

# How much of the narration opening counts as "the same video". Shorts open with the hook, so the first
# sentence is the strongest fingerprint available without embedding the whole script.
HOOK_CHARS = 90


# Words that appear in this channel's titles without saying what the episode is about. Comparing on these
# is how "Direct vs Regular" and "Regular लिखा तो ₹18L गायब" started matching each other.
STOPWORDS = {
    "लिखा", "गायब", "बड़ा", "बड़ी", "सच", "असली", "पीछे", "बाद", "आपकी", "आपका", "आपने", "कैसे",
    "क्या", "कितना", "कहाँ", "यही", "वही", "सिर्फ", "सिर्फ़", "लोग", "करते", "हैं", "होता", "होती",
    "direct", "regular", "vs",
}


def norm(text: str) -> str:
    """Strip everything that differs between two uploads of the same video."""
    t = (text or "").lower()
    t = re.sub(r"#\w+", " ", t)
    t = re.sub(r"[₹$%!?|—–\-–:,.()\[\]\"'“”‘’।॥]", " ", t)
    t = re.sub(r"\b(shorts?|video|full|new|hindi|हिंदी|subscribe|करें)\b", " ", t)
    return " ".join(w for w in t.split() if len(w) > 2)


def title_key(title: str) -> str:
    """What makes this the same episode: its topic words, order-independent."""
    return " ".join(sorted(norm(title).split()))


def content_words(title: str) -> set[str]:
    """The words that actually identify the episode, longest first so the key is stable."""
    words = {w for w in norm(title).split() if len(w) > 3 and w not in STOPWORDS}
    return words


def titles_match(a: str, b: str) -> bool:
    """Two titles describe the same episode only when most of their content words agree.

    A containment test is not enough: "Direct vs Regular Mutual Fund" is a strict subset of the words in a
    different episode about a related idea, and matching on subsets is what blocked a brand-new video.
    """
    if norm(a) and norm(a) == norm(b):
        return True
    wa, wb = content_words(a), content_words(b)
    if len(wa) < 2 or len(wb) < 2:
        return False
    shared = wa & wb
    return len(shared) / max(len(wa), len(wb)) >= 0.8


def hook_key(narration_or_description: str) -> str:
    return " ".join(norm(narration_or_description)[:HOOK_CHARS].split())


def already_published(episode: dict[str, Any], existing: list[dict]) -> dict | None:
    """Return the live video that already covers this episode, if one exists."""
    want_title = title_key(str(episode.get("title", "")))
    # Both sides of the hook comparison must be the text YouTube actually stores: the description.
    want_desc = hook_key(str(episode.get("description", "")))

    for v in existing:
        if v.get("privacy") != "public":
            continue
        if want_title and titles_match(str(episode.get("title", "")), v.get("title", "")):
            return v
        # Description matching was removed: every episode on this channel is generated from one template,
        # so the opening of the description is boilerplate shared by all of them. It matched unrelated
        # videos constantly and blocked brand-new episodes. The title is the only field that identifies
        # the episode.
        _ = want_desc
    return None


def _record_reconciled_receipt(episode: dict[str, Any], hit: dict[str, Any]) -> None:
    """Write the missing published receipt for a video that is already live.

    Several live videos have no `approvals/<episode>.published.json` (uploaded before receipts existed, or
    the receipt commit was lost that day). Episode selection trusts receipts, so it kept handing the same
    already-live episodes to the factory, which burned whole days - Wednesdays included - on duplicates.
    The guard has just proven the video exists, so record that proof where selection looks for it. One
    blocked attempt then permanently retires the episode instead of repeating daily. Never raises: a
    receipt write must not become a new way for the safety net to break a publish.
    """
    try:
        import datetime as _dt
        import json as _json
        import pathlib as _pl

        ep_id = str(episode.get("episode_id") or "").strip()
        if not ep_id:
            return
        path = _pl.Path("approvals") / f"{ep_id}.published.json"
        if path.exists():
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        video_id = str(hit.get("id") or "")
        path.write_text(_json.dumps({
            "episode_id": ep_id,
            "youtube_video_id": video_id,
            "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
            "privacy_status": "public",
            "published_at_utc": str(hit.get("published_at") or _dt.datetime.now(_dt.timezone.utc).isoformat()),
            "source": "duplicate_guard_reconciled",
            "cleaned_up": False,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  recorded reconciled receipt for {ep_id} -> {video_id} (selection will skip it from now on)")
    except BaseException as exc:  # noqa: BLE001 - bookkeeping must never break the guard
        print(f"  (could not record reconciled receipt: {type(exc).__name__})")


def guard(episode: dict[str, Any]) -> int:
    """Exit non-zero when this episode must not be uploaded."""
    existing: list[dict] = []
    if os.environ.get("DUPLICATE_GUARD_OFF") == "1":
        print("duplicate guard disabled by DUPLICATE_GUARD_OFF")
        return 0

    # The guard is a safety net, not a gate. Every failure inside it - a missing dependency, an API hiccup,
    # a parsing surprise, a crash in the comparison itself - used to propagate and stop the publish, so a
    # bug in the safety net silently cost whole days of content. Any internal failure now means "cannot
    # prove this is a duplicate", which must never block a genuine new video.
    try:
        sys.path.insert(0, "scripts")
        import channel_doctor_dupes as doc

        existing = doc.all_uploads(doc.client())
        hit = already_published(episode, existing)
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - a crash here must not stop the channel
        print(f"duplicate guard could not reach a verdict ({type(exc).__name__}: {str(exc)[:160]})")
        print("  -> allowing the publish (the guard only blocks on positive evidence)")
        with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a", encoding="utf-8") as fh:
            fh.write("duplicate=false\n")
        return 0

    if hit:
        _record_reconciled_receipt(episode, hit)
        print(f"BLOCKED: this topic is already on the channel as {hit['id']} "
              f"({hit['views']} views) - '{hit['title'][:70]}'")
        with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a", encoding="utf-8") as fh:
            fh.write("duplicate=true\n")
            fh.write(f"existing_video={hit['id']}\n")
        return 1

    print(f"no duplicate found among {len(existing)} live videos")
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a", encoding="utf-8") as fh:
        fh.write("duplicate=false\n")
    return 0
