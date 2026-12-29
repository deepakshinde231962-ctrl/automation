"""Automated Daily Content Factory & 'post kro' Command Parser.

Runs daily on GitHub Actions (`daily-content-factory.yml`) or locally:
1. Selects the next unposted, unqueued episode (or materializes the next
   100%-original episode from `episodes/daily-topic-bank.json`).
2. Auto-generates complete SEO metadata (Title, A/B variants, Description with
   chapters + educational disclaimer + hashtags, Tags, Pinned Comment).
3. Enforces BOTH:
   - Hindi Script, Pronunciation & Hook QC (`qc_script.py`)
   - Copyright & YPP Originality Shield (`copyright_guard.py`)
4. Builds HyperFrames storyboard, PNG thumbnail, SRT/VTT captions, and optional
   broadcast MP4 + Hindi voiceover.
5. Renders a clean GitHub Review Issue markdown card where the repo owner simply
   replies `post kro` to publish on YouTube (and auto-delete from GitHub 24h later).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from deep_explains.cleanup_posted import published_manifest_path
from deep_explains.copyright_guard import evaluate_copyright_and_ypp
from deep_explains.playlist_manager import classify_episode_playlist
from deep_explains.qc_script import evaluate_episode
from deep_explains.render_video import render_episode_mp4
from deep_explains.security import ROOT_DIR
from deep_explains.storyboard_engine import build_episode_package
from deep_explains.tts_provider import synthesize_narration

# Auto End Screen suggestions - ONLY videos that are LIVE public on the channel right now.
# Old 3-4 min parts (HFl7PByQCUA, WS0iYC_L0_M, e2WVjDukvAo etc.) were DELETED on 2026-12-02 and merged
# into the 10-14 min masters below — never reference a deleted ID again or the end card/description link 404s.
END_SCREEN_POOL = [
    {"id": "TJDoMCDD8_I", "title": "Psychology of Money: 7 Niyam (11 min)", "label": "BEST LONG #1"},
    {"id": "maxJ9zL0LP0", "title": "₹40,000 Salary के 5 Money Traps (11 min)", "label": "BEST LONG #2"},
    {"id": "lrmiOnvzmq4", "title": "₹10K × 20 साल: FD vs SIP असली Data (12 min)", "label": "BEST LONG #3"},
    {"id": "vYvmF57Yu9A", "title": "Richest Man in Babylon: 7 नियम (11 min)", "label": "BABYLON MASTER"},
    {"id": "vdBrksBG6Hw", "title": "Joseph Murphy: 30-Day Money Reset (12 min)", "label": "MURPHY MASTER"},
    {"id": "93RB8wrXTWk", "title": "₹60K Credit Card Trap: ₹3K भरे तो ₹900 ही घटा", "label": "MOST VIEWED SHORT"},
    {"id": "64hIaMjDk4w", "title": "₹50 Lakh का घर = ₹93 Lakh Cost?", "label": "TOP SHORT"},
    {"id": "UrU7SPU0SCc", "title": "₹10 Lakh FD का असली Return ₹0?", "label": "TOP SHORT"},
]

# Longs always suggest LONGS (watch-time fuel: a Short end card on a 12-min video wastes the session),
# Shorts suggest one long + one Short so the vertical audience graduates to long-form.
LONG_END_IDS = ["TJDoMCDD8_I", "maxJ9zL0LP0", "lrmiOnvzmq4", "vYvmF57Yu9A", "vdBrksBG6Hw"]
SHORT_END_IDS = ["93RB8wrXTWk", "64hIaMjDk4w", "UrU7SPU0SCc"]
_POOL_BY_ID = {v["id"]: v for v in END_SCREEN_POOL}


def get_end_screen_suggestions(episode_id: str, is_short: bool | None = None) -> list[dict]:
    """Pick 2 LIVE next videos deterministically: longs -> 2 other longs, shorts -> 1 long + 1 short."""
    h = sum(ord(c) for c in episode_id)
    if is_short is True:
        longs = [i for i in LONG_END_IDS if i != episode_id] or LONG_END_IDS
        shorts = [i for i in SHORT_END_IDS if i != episode_id] or SHORT_END_IDS
        return [_POOL_BY_ID[longs[h % len(longs)]], _POOL_BY_ID[shorts[h % len(shorts)]]]
    if is_short is False:
        pool = [i for i in LONG_END_IDS if i != episode_id] or LONG_END_IDS
        return [_POOL_BY_ID[pool[h % len(pool)]], _POOL_BY_ID[pool[(h + 1) % len(pool)]]]
    # Unknown format (legacy callers): rotate across the whole live pool
    return [END_SCREEN_POOL[h % len(END_SCREEN_POOL)], END_SCREEN_POOL[(h + 1) % len(END_SCREEN_POOL)]]


TOPIC_BANK_PATH = ROOT_DIR / "episodes" / "daily-topic-bank.json"
EPISODES_DIR = ROOT_DIR / "episodes"
APPROVALS_DIR = ROOT_DIR / "approvals"


def _fmt_mmss(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


BASE_TAG_POOL = [
    "personal finance hindi",
    "money tips india",
    "financial literacy hindi",
    "middle class india",
    "paisa kaise bachaye",
    "hindi finance explained",
    "investing for beginners india",
    "salary saving tips",
    "deep explains",
]


def _keyword_summary_line(title: str, spec: dict[str, Any], is_short: bool) -> str:
    """Craft a keyword-dense first paragraph — the snippet YouTube shows in search results."""
    bits: list[str] = []
    for key in ("hook_subtext", "reveal_subtext", "action_headline", "compare_headline"):
        raw = str(spec.get(key, "") or "").strip()
        if raw and raw not in bits:
            bits.append(raw)
    topics = " ".join(bits)[:220]
    money = re.findall(r"₹[\d.,]+\s*(?:Lakh|Crore|लाख|करोड़|K)?", title)
    headline = money[0] if money else ""
    parts = []
    if headline:
        parts.append(f"{headline} के पीछे का असली गणित:")
    else:
        parts.append("आज का असली Money Math:")
    if topics:
        parts.append(topics)
    parts.append(
        "हिंदी में Indian Personal Finance, EMI, Credit Card, SIP, Salary Budgeting और Tax की "
        "आसान व्याख्या — बिना किसी हाइप के।"
    )
    return " ".join(parts)[:400]


def build_episode_from_topic_spec(spec: dict[str, Any]) -> dict[str, Any]:
    """Compile a curated topic blueprint into a full 100%-QC, YPP-safe episode.json."""
    slug = str(spec["slug"])
    fmt = str(spec.get("format", "short"))
    is_short = fmt == "short"
    title = str(spec["title"])
    tags = list(spec.get("tags", ["deep explains", "personal finance hindi"]))
    # Guarantee a healthy Hindi finance tag spread (8-10 strong tags = better search discovery)
    for _t in BASE_TAG_POOL:
        if len(tags) >= 10:
            break
        if _t not in tags:
            tags.append(_t)
    pinned = str(spec.get("pinned_comment", "आपकी इस पर क्या राय है? कमेंट में बताएं!"))

    scenes: list[dict[str, Any]] = []
    if is_short:
        scenes = [
            {
                "id": "scene1_hook",
                "start": 0.0,
                "end": 10.0,
                "layout": "shock_hero",
                "badge": str(spec.get("badge", "MONEY REALITY")),
                "headline": str(spec["hook_headline"]),
                "subtext": str(spec["hook_subtext"]),
                "counter_from": int(spec.get("counter_from", 0)),
                "counter_to": int(spec.get("counter_to", 100000)),
                "accent": "danger",
                "narration": str(spec["hook_narration"]),
                "caption": str(spec["hook_caption"]),
            },
            {
                "id": "scene2_compare",
                "start": 10.0,
                "end": 21.0,
                "layout": "split_compare",
                "badge": "असली गणित",
                "headline": str(spec["compare_headline"]),
                "left_label": str(spec["left_label"]),
                "left_value": str(spec["left_value"]),
                "left_pct": int(spec.get("left_pct", 50)),
                "right_label": str(spec["right_label"]),
                "right_value": str(spec["right_value"]),
                "right_pct": int(spec.get("right_pct", 90)),
                "accent": "gold",
                "narration": str(spec["compare_narration"]),
                "caption": str(spec["compare_caption"]),
            },
            {
                "id": "scene3_reveal",
                "start": 21.0,
                "end": 32.0,
                "layout": "stamp_reveal",
                "badge": str(spec.get("reveal_badge", "HIDDEN FACT")),
                "headline": str(spec["reveal_headline"]),
                "stamp": str(spec["reveal_stamp"]),
                "subtext": str(spec["reveal_subtext"]),
                "accent": "danger",
                "narration": str(spec["reveal_narration"]),
                "caption": str(spec["reveal_caption"]),
            },
            {
                "id": "scene4_action",
                "start": 32.0,
                "end": 43.0,
                "layout": "checklist_cta",
                "badge": "ACTION PLAN",
                "headline": str(spec["action_headline"]),
                "items": list(spec["action_items"]),
                "cta": "अभी इसे सेव करें",
                "accent": "safe",
                "narration": str(spec["action_narration"]),
                "caption": str(spec["action_caption"]),
            },
            {
                "id": "scene5_cta",
                "start": 43.0,
                "end": 55.0,  # 12s end card (user standard: Shorts 12s, Longs 15s)
                "layout": "end_card",
                "badge": "आगे देखें 👇",
                "headline": "अगला Video ज़रूर देखें 👇",
                "accent": "gold",
                "narration": str(spec["cta_narration"]),
                "caption": "आगे देखें — Description में Link 👇 • Subscribe 🔔",
                "end_suggestions": get_end_screen_suggestions(slug, is_short=True),
            },
        ]
    else:
        cursor = 0.0
        for ch in spec.get("chapters", []):
            # True spoken duration from narration (~2.35 words/sec Hindi) + 1.5s pause, never the fake static duration
            raw_nar = str(ch.get("narration", ""))
            words = len(raw_nar.split())
            est_dur = round(max(55, words / 2.35 + 1.5))
            # Honor explicit duration only if narration already matches it (±20s), else use spoken estimate for honest 10-14m longs
            cfg_dur = float(ch.get("duration", 90.0))
            if abs(cfg_dur - est_dur) <= 22:
                dur = cfg_dur
            else:
                dur = float(est_dur)
            scene = {
                "id": str(ch["id"]),
                "start": round(cursor, 2),
                "end": round(cursor + dur, 2),
                "layout": str(ch.get("layout", "split_compare")),
                "badge": str(ch.get("badge", "CHAPTER")),
                "headline": str(ch["headline"]),
                "accent": str(ch.get("accent", "gold")),
                "narration": str(ch["narration"]),
                "caption": str(ch["caption"]),
            }
            for opt_key in (
                "subtext",
                "counter_from",
                "counter_to",
                "left_label",
                "left_value",
                "left_pct",
                "right_label",
                "right_value",
                "right_pct",
                "stamp",
                "items",
                "cta",
            ):
                if opt_key in ch:
                    scene[opt_key] = ch[opt_key]
            scenes.append(scene)
            cursor += dur

    # Auto-append End Screen scene for longs (last 15s shows 2 suggested videos)
    if not is_short and scenes:
        # Extend total duration by 15s for end card
        end_start = cursor
        end_suggestions = get_end_screen_suggestions(slug, is_short=False)
        scenes.append({
            "id": "scene_end_card",
            "start": round(end_start, 2),
            "end": round(end_start + 15.0, 2),
            "layout": "end_card",
            "badge": "आगे देखें — 1 Click में Play होगा",
            "headline": "वीडियो पसंद आया? ये 2 ज़रूर देखें 👇",
            "accent": "gold",
            "narration": "वीडियो पसंद आया तो आगे ये दो वीडियो आपके लिए सबसे ज़्यादा ज़रूरी हैं — पहला हमारा flagship deep-dive और दूसरा आपकी अगली money mistake रोकने वाला video। Description में दिए link पर click करके अभी देखें और Deep Explains को subscribe करना न भूलें।",
            "caption": "अगले 2 Videos — Description में Link 👇 • Subscribe 🔔",
            "end_suggestions": end_suggestions,
        })
        cursor += 15.0

    # Build rich SEO description.
    # Line 3 is what YouTube shows as the SEARCH SNIPPET and uses for topical ranking — it must carry
    # real Hindi search keywords for THIS topic, not generic filler that every video shares.
    keyword_line = _keyword_summary_line(title, spec, is_short)
    desc_lines = [title, "", keyword_line, ""]
    if not is_short and scenes:
        desc_lines.append("Timestamps / Chapters:")
        for sc in scenes:
            desc_lines.append(f"{_fmt_mmss(float(sc['start']))} - {sc['headline']}")
        desc_lines.append("")

    desc_lines.extend(
        [
            f"कमेंट में बताएं: {pinned}",
            "",
            "रोज़ाना ऐसे ही असली Personal Finance & Money Reality वीडियो के लिए Deep Explains (@DeepExplainsOfficial) को Subscribe करें।",
            "",
            "Disclaimer: यह वीडियो केवल शिक्षा और सामान्य जानकारी (educational purpose) के लिए है, व्यक्तिगत वित्तीय या निवेश सलाह (financial advice) नहीं है। किसी भी वित्तीय निर्णय से पहले स्वयं जांच करें या SEBI-पंजीकृत सलाहकार से परामर्श लें।",
            "",
            "#DeepExplains #PersonalFinanceHindi #MoneyRealityIndia "
            + ("#Shorts #YouTubeShorts #FinanceShorts" if is_short else "#WealthBuildingIndia #FinancialEducationHindi"),
        ]
    )

    return {
        "episode_id": slug,
        "profile": "deep-explains-finance",
        "format": fmt,
        "aspect_ratio": "9:16" if is_short else "16:9",
        "resolution": [1080, 1920] if is_short else [1920, 1080],
        "fps": 24,
        "language": "hi-IN",
        "title": title,
        "ab_title_variants": list(spec.get("ab_title_variants", [title])),
        "thumbnail": {
            "badge": str(spec.get("badge", "DEEP EXPLAINS")),
            "headline": str(spec["thumb_headline"]),
            "subheadline": str(spec["thumb_subheadline"]),
            "metric_left": spec["metric_left"] if isinstance(spec.get("metric_left"), dict)
            else {"label": "", "value": str(spec.get("metric_left") or ""), "tone": "danger"},
            "metric_right": spec["metric_right"] if isinstance(spec.get("metric_right"), dict)
            else {"label": "", "value": str(spec.get("metric_right") or ""), "tone": "safe"},
        },
        "description": "\n".join(desc_lines),
        "tags": tags,
        "pinned_comment": pinned,
        "scenes": scenes,
    }


def _review_marker_path(episode_id: str, approvals_dir: Path) -> Path:
    return approvals_dir / f"{episode_id}.review_ready.json"


def _review_marker_is_fresh(episode_id: str, approvals_dir: Path) -> bool:
    """True only when this episode was queued within the last day.

    The marker used to hide an episode permanently: it is written on every prepare and never cleared, so
    any episode that was rendered once but not published (a failed upload, a blocked duplicate, a day the
    factory simply ran out of slots) became invisible to selection forever. That is how the two genuine
    Long episodes sat unselectable for weeks while the factory burned its Wed/Sun slots on already-live
    January episodes. A marker older than a day proves nothing - if the episode had published, its receipt
    would say so - so stale markers are ignored and the episode is picked again.
    """
    marker = _review_marker_path(episode_id, approvals_dir)
    if not marker.exists():
        return False
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        when = dt.datetime.fromisoformat(str(data.get("prepared_at_utc", "")).replace("Z", "+00:00"))
    except Exception:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return (dt.datetime.now(dt.timezone.utc) - when) < dt.timedelta(hours=24)


def _title_norm(text: Any) -> str:
    """Normalized title for exact-match ghost detection; mirrors scripts/duplicate_guard.norm."""
    try:
        scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from duplicate_guard import norm as _guard_norm  # noqa: PLC0415

        return _guard_norm(str(text or ""))
    except Exception:
        cleaned = re.sub(r"#\w+", " ", str(text or "").lower())
        return " ".join(w for w in cleaned.split() if len(w) > 2)


def _retire_live_ghosts(
    live_videos: list[dict[str, Any]],
    ep_root: Path,
    app_root: Path,
    bank_path: Path,
) -> list[str]:
    """Retire every already-live episode that has no receipt, in ONE pass.

    Selection trusts `approvals/*.published.json`, so an episode that is live on the
    channel but receipt-less (lost commit, pre-receipt upload) kept being re-selected
    and burned whole publish slots on exact-title blocks at the gate — the 24-26 Dec
    2026 stall. When the caller can see the live channel, prove those episodes live
    here (exact normalized-title match only — never fuzzy, a genuine new video must
    never be retired by resemblance) and write the reconciled receipt where selection
    looks for it. Returns the retired episode ids. Never raises.
    """
    retired: list[str] = []
    try:
        live_by_norm: dict[str, dict[str, Any]] = {}
        for video in live_videos or []:
            if video.get("privacy") not in (None, "public"):
                continue
            key = _title_norm(video.get("title"))
            video_id = str(video.get("id") or "")
            if key and video_id:
                live_by_norm.setdefault(key, video)
        if not live_by_norm:
            return retired

        candidates: list[tuple[str, str]] = []  # (episode_id, title)
        if ep_root.exists():
            for ep_json in sorted(ep_root.glob("*/episode.json")):
                try:
                    ep_data = json.loads(ep_json.read_text(encoding="utf-8"))
                except Exception:
                    continue
                candidates.append(
                    (str(ep_data.get("episode_id", ep_json.parent.name)), str(ep_data.get("title", "")))
                )
        if bank_path.exists():
            try:
                bank = json.loads(bank_path.read_text(encoding="utf-8"))
                for spec in bank.get("topics", []):
                    slug = str(spec.get("slug") or "")
                    if slug:
                        candidates.append((slug, str(spec.get("title", ""))))
            except Exception:
                pass

        seen: set[str] = set()
        for ep_id, title in candidates:
            if not ep_id or ep_id in seen:
                continue
            seen.add(ep_id)
            if published_manifest_path(ep_id, app_root).exists():
                continue
            hit = live_by_norm.get(_title_norm(title))
            if not hit:
                continue
            video_id = str(hit.get("id") or "")
            receipt_path = published_manifest_path(ep_id, app_root)
            receipt_path.parent.mkdir(parents=True, exist_ok=True)
            receipt_path.write_text(
                json.dumps(
                    {
                        "episode_id": ep_id,
                        "youtube_video_id": video_id,
                        "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
                        "privacy_status": "public",
                        "published_at_utc": str(
                            hit.get("published_at") or dt.datetime.now(dt.timezone.utc).isoformat()
                        ),
                        "source": "live_reconcile_selection",
                        "cleaned_up": False,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )
            retired.append(ep_id)
            print(
                f"[live-reconcile] retired already-live {ep_id} -> {video_id} "
                "(receipt written; selection will skip it)"
            )
    except Exception as exc:  # noqa: BLE001 - bookkeeping must never break selection
        print(f"[live-reconcile] skipped ({type(exc).__name__}: {exc}) — receipt-based selection continues")
    return retired


def _fetch_live_videos_failopen() -> list[dict[str, Any]] | None:
    """Best-effort live-channel fetch for ghost retirement. None on any failure."""
    try:
        scripts_dir = str(Path(__file__).resolve().parents[2] / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        import channel_doctor_dupes as _doc  # noqa: PLC0415

        videos = _doc.all_uploads(_doc.client())
        print(f"[live-reconcile] fetched {len(videos)} live videos for ghost check")
        return videos
    except Exception as exc:  # noqa: BLE001 - fail open to receipt-based selection
        print(f"[live-reconcile] live fetch unavailable ({type(exc).__name__}: {exc}) — receipt-based selection continues")
        return None


def select_or_generate_next_episode(
    preferred_format: str | None = None,
    episodes_dir: Path | None = None,
    approvals_dir: Path | None = None,
    topic_bank_path: Path | None = None,
    include_already_queued: bool = False,
    live_videos: list[dict[str, Any]] | None = None,
    exclude_episodes: set[str] | None = None,
) -> tuple[Path, bool]:
    """Return `(episode_dir, newly_generated)` for the next unposted episode.

    Order:
    1. Existing `episodes/<slug>/episode.json` that is NOT published (and not already queued).
    2. Next uncreated topic in `episodes/daily-topic-bank.json` matching `preferred_format` (or any).

    `exclude_episodes` hard-skips slugs in both passes (advance-scheduling passes
    episodes already destined via a prepared-release asset for another date).
    """
    ep_root = episodes_dir or EPISODES_DIR
    app_root = approvals_dir or APPROVALS_DIR
    bank_path = topic_bank_path or TOPIC_BANK_PATH

    # 0. Live-aware: if the caller can see the channel, retire ALL already-live
    #    receipt-less episodes up front so selection never hands out a ghost.
    if live_videos:
        _retire_live_ghosts(live_videos, ep_root, app_root, bank_path)

    # 1. Check existing episode folders first
    if ep_root.exists():
        for ep_json in sorted(ep_root.glob("*/episode.json")):
            ep_data = json.loads(ep_json.read_text(encoding="utf-8"))
            ep_id = str(ep_data.get("episode_id", ep_json.parent.name))
            if exclude_episodes and ep_id in exclude_episodes:
                continue
            if preferred_format and ep_data.get("format") != preferred_format:
                continue
            if published_manifest_path(ep_id, app_root).exists():
                continue
            if not include_already_queued and _review_marker_is_fresh(ep_id, app_root):
                continue
            return ep_json.parent, False

    # 2. Materialize next topic from daily-topic-bank.json
    if bank_path.exists():
        bank = json.loads(bank_path.read_text(encoding="utf-8"))
        topics = bank.get("topics", [])
        # First try matching preferred_format, then fallback to any uncreated topic
        candidates = [
            t for t in topics if (not preferred_format or t.get("format") == preferred_format)
        ] + [t for t in topics if preferred_format and t.get("format") != preferred_format]

        seen: set[str] = set()
        for spec in candidates:
            slug = str(spec["slug"])
            if slug in seen:
                continue
            seen.add(slug)
            if exclude_episodes and slug in exclude_episodes:
                continue
            if published_manifest_path(slug, app_root).exists():
                continue
            ep_dir = ep_root / slug
            ep_json = ep_dir / "episode.json"
            if ep_json.exists():
                continue
            ep_dir.mkdir(parents=True, exist_ok=True)
            episode = build_episode_from_topic_spec(spec)
            ep_json.write_text(json.dumps(episode, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return ep_dir, True

    raise RuntimeError(
        "All episodes in episodes/ and daily-topic-bank.json are already queued or published! "
        "Add new topics to episodes/daily-topic-bank.json or run with --include-queued."
    )


def generate_review_issue_markdown(
    episode: dict[str, Any],
    qc_report: dict[str, Any],
    copyright_report: dict[str, Any],
    render_info: dict[str, Any],
    artifact_name: str | None = None,
    run_url: str | None = None,
) -> str:
    """Create a mobile-friendly Hinglish GitHub Issue review card with 'post kro' trigger."""
    ep_id = str(episode["episode_id"])
    fmt_label = "YouTube Short (9:16)" if episode.get("format") == "short" else "Long-Form Flagship (16:9)"
    target_pl = classify_episode_playlist(episode)
    ab_list = "\n".join(f"- `{t}`" for t in episode.get("ab_title_variants", []))
    tags_str = ", ".join(episode.get("tags", []))
    script_lines = []
    for i, sc in enumerate(episode.get("scenes", []), start=1):
        script_lines.append(f"{i}. **[{sc.get('badge', sc.get('id'))}]** {sc.get('narration', '')}")
    script_preview = "\n".join(script_lines)

    artifact_section = (
        f"- **Download Ready MP4 & Thumbnail:** [GitHub Actions Run]({run_url}) → Artifact **`{artifact_name}`**"
        if run_url and artifact_name
        else f"- **Local Rendered MP4:** `{render_info.get('output_mp4') or 'Rendered at publish time'}`"
    )

    return f"""<!-- deep-explains-episode: {ep_id} -->
## Daily Video Ready for Your Approval (`post kro`)

| Field | Details |
|---|---|
| **Episode ID** | `{ep_id}` |
| **Format** | {fmt_label} |
| **Auto Topic Playlist** | **{target_pl['title']}** |
| **Hindi Script & Hook QC** | **{qc_report['score']}/100** (`{'PASS' if qc_report['passed'] else 'FAIL'}`) |
| **Copyright & YPP Shield** | **{copyright_report['score']}/100** (`{'100% COPYRIGHT SAFE' if copyright_report['copyright_safe'] else 'BLOCKED'}` • Max overlap: `{round(copyright_report['max_similarity_ratio'] * 100, 1)}%`) |
| **Audio / Visual Rights** | 100% Original Procedural Soundtrack + OFL Hind Fonts + Original Motion Graphics (Zero Content ID Risk) |
| **Storage Policy** | YouTube par post hone ke **24 hours (1 day)** baad GitHub artifacts automatically delete ho jayenge |

{artifact_section}

---

### Title
**{episode['title']}**

### A/B Test Title Variants
{ab_list}

### Description (Auto-Filled on Upload)
```text
{episode.get('description', '')}
```

### Tags
`{tags_str}`

### Pinned Comment (Copy After Upload)
> {episode.get('pinned_comment', '')}

<details>
<summary>Full Hindi Script Preview ({len(episode.get('scenes', []))} scenes)</summary>

{script_preview}

</details>

---

### Aapko Kya Karna Hai? (Sirf 1 Comment!)
Neeche comment mein bas yeh likh dein:
- **`post kro`** → YouTube par **PUBLIC** upload + Custom Thumbnail set + 24 ghante baad GitHub se auto-delete!
- **`post private`** → Pehle YouTube Studio mein **Private** upload (aap baad mein Public kar sakte hain)
- **`post unlisted`** → **Unlisted** link par upload
- **`skip`** → Is video ko skip karein aur GitHub preview artifact turant delete karein

*(Security: Sirf repository OWNER ke comment par hi yeh workflow chalega — koi aur user trigger nahi kar sakta.)*
"""


def prepare_daily_episode(
    episode_dir: Path | None = None,
    preferred_format: str | None = None,
    tts_provider: str = "dry-run",
    render_mp4: bool = False,
    fps: int = 24,
    mark_review_ready: bool = True,
    artifact_name: str | None = None,
    run_url: str | None = None,
    episodes_dir: Path | None = None,
    approvals_dir: Path | None = None,
    topic_bank_path: Path | None = None,
) -> dict[str, Any]:
    """End-to-end daily preparation: select/create -> QC -> Copyright Shield -> build -> review card."""
    ep_root = episodes_dir or EPISODES_DIR
    app_root = approvals_dir or APPROVALS_DIR

    newly_generated = False
    if episode_dir is None:
        # Opt-in live-aware selection (factory workflow sets this): when runtime
        # YouTube credentials are present, retire already-live receipt-less ghosts
        # before picking, so a ghost can never burn a publish slot. Fail-open.
        live_videos = (
            _fetch_live_videos_failopen()
            if os.environ.get("DEEP_EXPLAINS_LIVE_RECONCILE") == "1"
            else None
        )
        episode_dir, newly_generated = select_or_generate_next_episode(
            preferred_format=preferred_format,
            episodes_dir=ep_root,
            approvals_dir=app_root,
            topic_bank_path=topic_bank_path,
            live_videos=live_videos,
        )

    ep_json = episode_dir / "episode.json"
    episode = json.loads(ep_json.read_text(encoding="utf-8"))
    ep_id = str(episode["episode_id"])

    qc = evaluate_episode(episode)
    if not qc.passed:
        raise RuntimeError(f"Daily prepare BLOCKED: QC failed for {ep_id} ({qc.score}/100).")

    c_guard = evaluate_copyright_and_ypp(episode, episodes_dir=ep_root)
    if not c_guard.copyright_safe or not c_guard.ypp_safe:
        raise RuntimeError(
            f"Daily prepare BLOCKED: Copyright/YPP guard failed for {ep_id} ({c_guard.score}/100): "
            + "; ".join(f.message for f in c_guard.findings if f.severity == "error")
        )

    pkg = build_episode_package(episode_dir)
    build_dir = Path(pkg["build_dir"])

    tts_res = synthesize_narration(episode=episode, output_dir=build_dir, provider=tts_provider)
    audio_path = Path(tts_res.audio_path) if tts_res.audio_path else None

    render_res = render_episode_mp4(
        episode=episode,
        build_dir=build_dir,
        audio_path=audio_path,
        render_mp4=render_mp4,
        fps=fps,
    )

    render_info = {
        "status": render_res.status,
        "renderer_used": render_res.renderer_used,
        "output_mp4": render_res.output_mp4,
        "thumbnail_png": render_res.thumbnail_png,
        "duration_seconds": render_res.duration_seconds,
        "size_bytes": render_res.size_bytes,
    }

    review_md = generate_review_issue_markdown(
        episode=episode,
        qc_report=qc.to_dict(),
        copyright_report=c_guard.to_dict(),
        render_info=render_info,
        artifact_name=artifact_name,
        run_url=run_url,
    )
    review_md_path = build_dir / "review_issue.md"
    review_md_path.write_text(review_md, encoding="utf-8")

    if mark_review_ready:
        marker = _review_marker_path(ep_id, app_root)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(
            json.dumps(
                {
                    "episode_id": ep_id,
                    "title": episode["title"],
                    "format": episode.get("format", "short"),
                    "qc_score": qc.score,
                    "copyright_score": c_guard.score,
                    "prepared_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "status": "awaiting_post_kro_approval",
                },
                indent=2,
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )

    return {
        "episode_id": ep_id,
        "episode_dir": str(episode_dir),
        "title": episode["title"],
        "format": episode.get("format", "short"),
        "newly_generated": newly_generated,
        "qc_score": qc.score,
        "copyright_score": c_guard.score,
        "copyright_safe": c_guard.copyright_safe,
        "ypp_safe": c_guard.ypp_safe,
        "build_dir": str(build_dir),
        "review_issue_md": str(review_md_path),
        "render": render_info,
    }


def parse_post_command(comment_body: str) -> dict[str, Any]:
    """Parse owner's GitHub Issue comment into an explicit action.

    Recognized commands (case-insensitive, Hinglish & English friendly):
    - `post kro` / `post karo` / `post kro public` / `post public` / `publish` -> publish (public)
    - `post private` / `post kro private` -> publish (private)
    - `post unlisted` / `post kro unlisted` -> publish (unlisted)
    - `skip` / `reject` / `mat post karo` / `cancel` -> skip
    - Anything else -> ignore (never triggers upload!)
    """
    cleaned = re.sub(r"\s+", " ", (comment_body or "").strip().lower())
    if not cleaned:
        return {"action": "ignore", "privacy": None}

    if re.search(r"\b(skip|reject|cancel|mat\s+post|nahi\s+post|dont\s+post|don't\s+post)\b", cleaned):
        return {"action": "skip", "privacy": None}

    is_post_cmd = bool(
        re.search(
            r"^(?:/?post\s+(?:kro|karo|krdo|kardo|it|now|public|private|unlisted)|/?publish|/?approve\s+and\s+post)\b",
            cleaned,
        )
    )
    if not is_post_cmd:
        return {"action": "ignore", "privacy": None}

    if "private" in cleaned:
        return {"action": "publish", "privacy": "private"}
    if "unlisted" in cleaned:
        return {"action": "publish", "privacy": "unlisted"}
    return {"action": "publish", "privacy": "public"}


def extract_episode_id_from_issue_body(issue_body: str) -> str | None:
    m = re.search(r"<!--\s*deep-explains-episode:\s*([a-zA-Z0-9._-]+)\s*-->", issue_body or "")
    return m.group(1) if m else None
