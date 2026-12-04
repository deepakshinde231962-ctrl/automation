"""Topic-wise YouTube Playlist Classifier & Auto-Sync Manager.

Maps every episode (all 73 pre-loaded episodes + any future topic) cleanly to one of the
channel's SEO-optimized Hindi Personal Finance playlists, creates missing playlists on
YouTube without duplicates, and automatically adds every newly uploaded video to its
topic playlist.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from deep_explains.security import ROOT_DIR

PLAYLISTS_CONFIG_PATH = ROOT_DIR / "config" / "playlists.json"
PLAYLISTS_STATE_PATH = ROOT_DIR / "approvals" / "playlists.state.json"

# Explicit overrides ensure crisp topic boundaries when a title spans 2 themes.
EXPLICIT_SLUG_PLAYLIST_MAP: dict[str, str] = {
    # 1. Credit Card, EMI & Loan Traps
    "2026-11-short-01-credit-card-trap": "credit-card-loan-traps",
    "2026-12-short-02-emi-vs-rent-shock": "credit-card-loan-traps",
    "2026-12-short-06-no-cost-emi-truth": "credit-card-loan-traps",
    "2026-12-short-07-car-20-4-10-rule": "credit-card-loan-traps",
    "2026-12-short-11-cibil-score-750-secret": "credit-card-loan-traps",
    "2026-12-long-04-home-loan-prepayment-hack": "credit-card-loan-traps",
    "2026-12-long-06-how-banks-make-money-from-you": "credit-card-loan-traps",
    "2026-12-short-27-credit-card-reward-trap": "credit-card-loan-traps",
    "2026-12-short-29-rent-inflation-vs-salary": "credit-card-loan-traps",
    "2027-01-short-32-personal-loan-flat-vs-reducing": "credit-card-loan-traps",
    "2027-01-short-33-indian-wedding-debt-trap": "credit-card-loan-traps",
    "2027-01-short-36-buy-now-pay-later-trap": "credit-card-loan-traps",
    "2027-01-short-40-credit-card-emi-vs-personal-loan": "credit-card-loan-traps",
    "2027-01-short-44-debt-snowball-vs-avalanche": "credit-card-loan-traps",
    "2027-01-short-50-used-car-vs-new-car-math": "credit-card-loan-traps",
    "2027-01-short-51-free-credit-card-lounge-myth": "credit-card-loan-traps",
    "2027-01-short-57-gold-loan-vs-personal-loan": "credit-card-loan-traps",
    # 2. SIP, Mutual Funds & Wealth Blueprint
    "2026-12-long-03-sip-vs-fd-vs-gold-20yr": "sip-mutual-funds-wealth",
    "2026-12-short-12-delay-sip-5yr-cost": "sip-mutual-funds-wealth",
    "2026-12-short-13-mutual-fund-regular-vs-direct": "sip-mutual-funds-wealth",
    "2026-12-short-17-stepup-sip-magic": "sip-mutual-funds-wealth",
    "2026-12-short-18-gold-jewellery-vs-etf": "sip-mutual-funds-wealth",
    "2026-12-short-21-rule-of-72-doubling": "sip-mutual-funds-wealth",
    "2026-12-short-26-index-vs-active-funds-spiva": "sip-mutual-funds-wealth",
    "2026-12-long-07-1-crore-roadmap-middle-class": "sip-mutual-funds-wealth",
    "2026-12-short-28-zero-to-first-sip-guide": "sip-mutual-funds-wealth",
    "2027-01-short-31-swp-monthly-income-math": "sip-mutual-funds-wealth",
    "2027-01-long-08-psychology-of-indian-stock-market-crashes": "sip-mutual-funds-wealth",
    "2027-01-short-45-mutual-fund-overlap-trap": "sip-mutual-funds-wealth",
    "2027-01-short-46-dividend-vs-growth-mf-trap": "sip-mutual-funds-wealth",
    "2027-01-short-49-sip-date-myth-busted": "sip-mutual-funds-wealth",
    "2027-01-short-53-sip-vs-lumpsum-bonus-math": "sip-mutual-funds-wealth",
    "2027-01-short-54-small-cap-fomo-trap": "sip-mutual-funds-wealth",
    "2027-01-short-59-index-fund-rebalancing-rule": "sip-mutual-funds-wealth",
    # 3. Middle-Class Salary, Budgeting & Money Habits
    "2026-12-long-01-indian-middle-class-trap": "salary-saving-budget-rules",
    "2026-12-short-05-upi-micro-leak": "salary-saving-budget-rules",
    "2026-12-short-14-salary-50-30-20-india": "salary-saving-budget-rules",
    "2026-12-short-15-lifestyle-inflation-trap": "salary-saving-budget-rules",
    "2026-12-short-30-60-day-wealth-reset": "salary-saving-budget-rules",
    "2027-01-short-37-salary-negotiation-3-scripts": "salary-saving-budget-rules",
    "2027-01-short-41-5-signs-you-are-doing-better-financially": "salary-saving-budget-rules",
    "2027-01-short-47-inflation-shock-2006-vs-2026": "salary-saving-budget-rules",
    "2027-01-short-48-2-account-automatic-budget": "salary-saving-budget-rules",
    "2027-01-short-55-joint-money-talk-couples": "salary-saving-budget-rules",
    "2027-01-short-56-subscription-vampire-leak": "salary-saving-budget-rules",
    "2027-01-short-58-side-income-vs-saving-limit": "salary-saving-budget-rules",
    "2027-01-short-60-66-day-money-challenge-recap": "salary-saving-budget-rules",
    "2027-01-long-13-complete-2027-indian-investor-masterclass": "salary-saving-budget-rules",
    # 4. Income Tax, FD, PPF, EPF & Retirement Planning
    "2026-12-short-04-fd-inflation-truth": "tax-retirement-govt-schemes",
    "2026-12-short-16-nps-tax-retirement-math": "tax-retirement-govt-schemes",
    "2026-12-short-19-ppf-5th-date-secret": "tax-retirement-govt-schemes",
    "2026-12-short-22-old-vs-new-tax-regime": "tax-retirement-govt-schemes",
    "2026-12-short-24-child-education-inflation": "tax-retirement-govt-schemes",
    "2026-12-short-25-epf-vpf-hidden-crorepati": "tax-retirement-govt-schemes",
    "2027-01-short-34-budget-2027-tax-saving-march": "tax-retirement-govt-schemes",
    "2027-01-short-38-senior-citizen-scss-safe-income": "tax-retirement-govt-schemes",
    "2027-01-short-43-4-percent-fire-india-math": "tax-retirement-govt-schemes",
    "2027-01-long-10-middle-class-retirement-truth-india": "tax-retirement-govt-schemes",
    "2027-01-long-12-india-middle-class-tax-saving-blueprint": "tax-retirement-govt-schemes",
    # 5. Insurance Mistakes, Emergency Fund & Scam Shield
    "2026-12-short-03-4-percent-scam-math": "insurance-scams-safety",
    "2026-12-short-08-ulip-vs-term-sip": "insurance-scams-safety",
    "2026-12-short-09-emergency-fund-30days": "insurance-scams-safety",
    "2026-12-short-10-health-insurance-copay-trap": "insurance-scams-safety",
    "2026-12-short-20-term-insurance-3-mistakes": "insurance-scams-safety",
    "2026-12-short-23-stock-tip-telegram-scam": "insurance-scams-safety",
    "2027-01-short-35-digital-arrest-scam-shield": "insurance-scams-safety",
    "2027-01-short-39-health-super-topup-hack": "insurance-scams-safety",
    "2027-01-short-42-nominee-vs-legal-heir-india": "insurance-scams-safety",
    "2027-01-short-52-emergency-gold-vs-liquid-fund": "insurance-scams-safety",
    # 6. Rich Mindset & Classic Finance Books
    "2026-12-long-02-psychology-of-money-complete": "money-books-psychology",
    "2026-12-long-05-rich-dad-poor-dad-india": "money-books-psychology",
    "2027-01-long-09-atomic-habits-money-edition-hindi": "money-books-psychology",
    "2027-01-long-11-richest-man-in-babylon-india": "money-books-psychology",
}


def load_playlist_catalog(config_path: Path | None = None) -> dict[str, Any]:
    path = config_path or PLAYLISTS_CONFIG_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def load_playlist_state(state_path: Path | None = None) -> dict[str, Any]:
    path = state_path or PLAYLISTS_STATE_PATH
    if not path.exists():
        return {"updated_at_utc": None, "playlists": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_playlist_state(state: dict[str, Any], state_path: Path | None = None) -> Path:
    path = state_path or PLAYLISTS_STATE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    path.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def classify_episode_playlist(
    episode: dict[str, Any] | str,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Return the matching topic playlist definition for an episode dict or slug."""
    catalog = load_playlist_catalog(config_path=config_path)
    playlists = catalog["playlists"]
    by_key = {p["key"]: p for p in playlists}

    if isinstance(episode, str):
        slug = episode
        haystack = slug.lower()
        explicit_key = ""
    else:
        slug = str(episode.get("episode_id") or episode.get("slug") or "")
        explicit_key = str(episode.get("playlist_key") or "").strip()
        tags_str = " ".join(str(t) for t in episode.get("tags", []))
        haystack = f"{slug} {episode.get('title', '')} {tags_str}".lower()

    if explicit_key and explicit_key in by_key:
        return by_key[explicit_key]

    if slug in EXPLICIT_SLUG_PLAYLIST_MAP:
        mapped_key = EXPLICIT_SLUG_PLAYLIST_MAP[slug]
        if mapped_key in by_key:
            return by_key[mapped_key]

    # Fallback keyword scoring for brand-new episodes added later
    best_playlist = playlists[0]
    best_score = -1
    for pl in playlists:
        score = sum(1 for kw in pl.get("keywords", []) if kw.lower() in haystack)
        if score > best_score:
            best_score = score
            best_playlist = pl
    return best_playlist


def _list_channel_playlists(youtube: Any) -> dict[str, str]:
    """Return {normalized_title: playlist_id} for the authenticated YouTube channel."""
    existing: dict[str, str] = {}
    page_token: str | None = None
    while True:
        req = youtube.playlists().list(
            part="snippet,status",
            mine=True,
            maxResults=50,
            pageToken=page_token,
        )
        resp = req.execute()
        for item in resp.get("items", []):
            title = str(item.get("snippet", {}).get("title", "")).strip()
            pid = str(item.get("id", "")).strip()
            if title and pid:
                existing[title.lower()] = pid
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return existing


def _list_playlist_video_ids(youtube: Any, playlist_id: str) -> set[str]:
    """Return set of videoIds already present in a YouTube playlist."""
    video_ids: set[str] = set()
    page_token: str | None = None
    while True:
        resp = (
            youtube.playlistItems()
            .list(
                part="snippet",
                playlistId=playlist_id,
                maxResults=50,
                pageToken=page_token,
            )
            .execute()
        )
        for item in resp.get("items", []):
            vid = str(item.get("snippet", {}).get("resourceId", {}).get("videoId", "")).strip()
            if vid:
                video_ids.add(vid)
        page_token = resp.get("nextPageToken")
        if not page_token:
            break
    return video_ids


def ensure_topic_playlist_id(
    youtube: Any,
    playlist_spec: dict[str, Any],
    privacy_status: str = "public",
    existing_by_title: dict[str, str] | None = None,
    state_path: Path | None = None,
) -> tuple[str, bool]:
    """Ensure a topic playlist exists on YouTube (reusing existing ones) and return (playlist_id, created)."""
    key = str(playlist_spec["key"])
    title = str(playlist_spec["title"]).strip()
    description = str(playlist_spec.get("description", "")).strip()

    state = load_playlist_state(state_path=state_path)
    known = state.setdefault("playlists", {})
    lookup = existing_by_title if existing_by_title is not None else _list_channel_playlists(youtube)
    existing_id = lookup.get(title.lower()) or ""

    # Cached playlist id still needs a copy refresh — an early return here silently froze every
    # playlist description at its original creation wording.
    if not existing_id and key in known and known[key].get("playlist_id"):
        existing_id = str(known[key]["playlist_id"])
    created = False
    if existing_id:
        pid = existing_id
        # KEEP DESCRIPTIONS FRESH: playlist descriptions are a top search-ranking surface on YouTube
        # and were previously write-once at creation, so improved keyword-rich copy never went live.
        try:
            live = youtube.playlists().list(part="snippet", id=pid, maxResults=1).execute()
            item = (live.get("items") or [{}])[0]
            live_desc = str(item.get("snippet", {}).get("description", "")).strip()
            live_title = str(item.get("snippet", {}).get("title", "")).strip()
            if description and live_desc != description:
                youtube.playlists().update(
                    part="snippet",
                    body={
                        "id": pid,
                        "snippet": {
                            "title": live_title or title,
                            "description": description[:4900],
                            "defaultLanguage": "hi",
                        },
                    },
                ).execute()
        except Exception:
            pass  # never block a publish on a playlist description refresh
    else:
        resp = (
            youtube.playlists()
            .insert(
                part="snippet,status",
                body={
                    "snippet": {
                        "title": title,
                        "description": description,
                        "defaultLanguage": "hi",
                    },
                    "status": {
                        "privacyStatus": privacy_status,
                    },
                },
            )
            .execute()
        )
        pid = str(resp["id"])
        lookup[title.lower()] = pid
        created = True

    known[key] = {
        "playlist_id": pid,
        "title": title,
        "url": f"https://www.youtube.com/playlist?list={pid}",
        "privacy_status": privacy_status,
    }
    save_playlist_state(state, state_path=state_path)
    return pid, created


def add_video_to_topic_playlist(
    youtube: Any,
    video_id: str,
    episode: dict[str, Any] | str,
    privacy_status: str = "public",
    config_path: Path | None = None,
    state_path: Path | None = None,
) -> dict[str, Any]:
    """Best-effort add of an uploaded video to its matching topic playlist on YouTube."""
    pl_spec = classify_episode_playlist(episode, config_path=config_path)
    result: dict[str, Any] = {
        "playlist_key": pl_spec["key"],
        "playlist_title": pl_spec["title"],
        "playlist_id": None,
        "playlist_url": None,
        "playlist_status": "skipped",
    }
    if not video_id:
        return result

    try:
        pid, _ = ensure_topic_playlist_id(
            youtube=youtube,
            playlist_spec=pl_spec,
            privacy_status=privacy_status,
            state_path=state_path,
        )
        existing_vids = _list_playlist_video_ids(youtube, pid)
        if video_id in existing_vids:
            status = "already_in_playlist"
        else:
            youtube.playlistItems().insert(
                part="snippet",
                body={
                    "snippet": {
                        "playlistId": pid,
                        "resourceId": {
                            "kind": "youtube#video",
                            "videoId": video_id,
                        },
                    }
                },
            ).execute()
            status = "added"
        result.update(
            {
                "playlist_id": pid,
                "playlist_url": f"https://www.youtube.com/playlist?list={pid}",
                "playlist_status": status,
            }
        )
    except Exception as exc:
        result["playlist_status"] = f"skipped ({exc})"
    return result


def sync_all_topic_playlists(
    youtube: Any | None = None,
    privacy_status: str = "public",
    execute: bool = False,
    config_path: Path | None = None,
    state_path: Path | None = None,
    approvals_dir: Path | None = None,
) -> dict[str, Any]:
    """Create all 6 topic playlists on YouTube and backfill already-published videos."""
    catalog = load_playlist_catalog(config_path=config_path)
    playlists = catalog["playlists"]
    app_dir = approvals_dir or (ROOT_DIR / "approvals")

    published_receipts: list[dict[str, Any]] = []
    if app_dir.exists():
        for rec_file in sorted(app_dir.glob("*.published.json")):
            try:
                rec = json.loads(rec_file.read_text(encoding="utf-8"))
                vid = rec.get("youtube_video_id") or rec.get("video_id")
                if vid:
                    rec["video_id"] = vid
                    published_receipts.append(rec)
            except Exception:
                continue

    if not execute:
        preview = []
        for pl in playlists:
            matched_published = [
                r["episode_id"]
                for r in published_receipts
                if classify_episode_playlist(r["episode_id"], config_path=config_path)["key"] == pl["key"]
            ]
            preview.append(
                {
                    "key": pl["key"],
                    "title": pl["title"],
                    "privacy_status": privacy_status,
                    "published_videos_to_backfill": matched_published,
                }
            )
        return {
            "status": "dry_run",
            "playlist_count": len(playlists),
            "playlists": preview,
        }

    if youtube is None:
        raise RuntimeError("Authenticated YouTube API client is required when execute=True.")

    existing_by_title = _list_channel_playlists(youtube)
    synced_playlists: list[dict[str, Any]] = []
    created_count = 0
    reused_count = 0
    for pl in playlists:
        pid, created = ensure_topic_playlist_id(
            youtube=youtube,
            playlist_spec=pl,
            privacy_status=privacy_status,
            existing_by_title=existing_by_title,
            state_path=state_path,
        )
        if created:
            created_count += 1
        else:
            reused_count += 1
        synced_playlists.append(
            {
                "key": pl["key"],
                "title": pl["title"],
                "playlist_id": pid,
                "url": f"https://www.youtube.com/playlist?list={pid}",
                "action": "created" if created else "reused",
            }
        )

    backfilled: list[dict[str, Any]] = []
    for rec in published_receipts:
        ep_id = str(rec["episode_id"])
        vid = str(rec["video_id"])
        res = add_video_to_topic_playlist(
            youtube=youtube,
            video_id=vid,
            episode=ep_id,
            privacy_status=privacy_status,
            config_path=config_path,
            state_path=state_path,
        )
        backfilled.append({"episode_id": ep_id, "video_id": vid, **res})

    return {
        "status": "synced",
        "created_count": created_count,
        "reused_count": reused_count,
        "playlists": synced_playlists,
        "backfilled_videos": backfilled,
    }
