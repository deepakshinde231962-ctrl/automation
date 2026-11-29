"""YouTube Old-Video Growth Diagnostics, SEO Metadata Rewrite & Photo Thumbnail Booster.

Inspects all existing videos on the authenticated channel, diagnoses exact reasons
why views are flat (CTR-killing 'Ep N' prefixes, thin descriptions, missing Hindi
language/category tags, missing custom thumbnails, orphaned from playlists), and
surgically updates metadata, uploads fresh photo-backed 1280x720 PNG thumbnails,
and links finance videos into the live topic playlists.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path
from typing import Any

from deep_explains.playlist_manager import add_video_to_topic_playlist, classify_episode_playlist
from deep_explains.storyboard_engine import generate_thumbnail_svg
from deep_explains.svg_video_renderer import render_thumbnail_png

EPISODE_PREFIX_RE = re.compile(
    r"^\s*(?:ep(?:isode)?\.?\s*#?\d+|part\s*#?\d+|#\d+|भाग\s*\d+|एपिसोड\s*\d+)\s*[:\-–—|.]*\s*",
    re.IGNORECASE,
)
ISO_DUR_RE = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")

FINANCE_KEYWORDS = (
    "money", "पैसा", "पैसे", "salary", "सैलरी", "credit", "क्रेडिट", "loan", "लोन", "emi", "ईएमआई",
    "sip", "mutual", "bank", "बैंक", "tax", "टैक्स", "scam", "स्कैम", "invest", "निवेश", "rich",
    "अमीर", "middle class", "मिडिल क्लास", "कर्ज़", "कर्ज", "ब्याज", "interest", "save", "बचत",
    "rent", "किराया", "fd", "gold", "insurance", "बीमा", "stock", "share", "nifty", "sebi", "rbi",
    "business", "बिज़नेस", "income", "कमाई", "crore", "करोड़", "lakh", "लाख", "rupee", "₹", "debt",
    "trap", "finance", "फाइनेंस", "wealth", "budget", "बजट", "upi", "pension", "retirement",
)

OFF_NICHE_KEYWORDS = (
    "hanuman", "chalisa", "हनुमान", "चालीसा", "bhajan", "भजन", "aarti", "आरती",
    "mantra", "stotra", "whatsapp status", "ringtone", "dj remix",
)


def parse_iso8601_duration_seconds(dur: str) -> int:
    m = ISO_DUR_RE.match((dur or "").strip())
    if not m:
        return 0
    h = int(m.group(1) or 0)
    mins = int(m.group(2) or 0)
    secs = int(m.group(3) or 0)
    return h * 3600 + mins * 60 + secs


def detect_video_niche(title: str, description: str, tags: list[str]) -> str:
    blob = f"{title} {description} {' '.join(tags)}".lower()
    if any(k in blob for k in OFF_NICHE_KEYWORDS):
        return "off_niche"
    if any(k in blob for k in FINANCE_KEYWORDS):
        return "finance"
    return "explainer"


def diagnose_video_low_views(video: dict[str, Any]) -> list[str]:
    """Identify specific concrete YouTube algorithm/CTR bottlenecks on an existing video."""
    issues: list[str] = []
    title = str(video.get("title", ""))
    desc = str(video.get("description", ""))
    tags = list(video.get("tags", []))
    dur_sec = int(video.get("duration_seconds", 0))
    cat_id = str(video.get("category_id", ""))
    lang = str(video.get("default_language", "") or "")
    audio_lang = str(video.get("default_audio_language", "") or "")
    views = int(video.get("views", 0))
    niche = str(video.get("niche", "explainer"))

    if niche == "off_niche":
        issues.append("Off-niche topic confuses YouTube audience algorithm")
    if EPISODE_PREFIX_RE.search(title):
        issues.append("Title starts with 'Ep N / Episode' (hurts browse CTR — new viewers skip episodes)")
    if len(title) < 28:
        issues.append("Title too short / missing curiosity hook or searchable Hindi keywords")
    elif len(title) > 85:
        issues.append("Title gets truncated on mobile feed (>85 chars)")
    if dur_sec > 0 and dur_sec <= 65 and "#shorts" not in f"{title} {desc}".lower():
        issues.append("Short <=65s missing #Shorts discovery tag")
    if len(desc.strip()) < 220:
        issues.append("Thin description (<220 chars) — YouTube AI lacks context & search keywords")
    if len(tags) < 6:
        issues.append(f"Weak/missing tags ({len(tags)} tags) — low Hindi search discoverability")
    if cat_id != "27":
        issues.append(f"Category is '{cat_id or 'unset'}' instead of Education (27)")
    if not lang.lower().startswith("hi") or not audio_lang.lower().startswith("hi"):
        issues.append("Missing Hindi language metadata (defaultLanguage/defaultAudioLanguage != hi)")
    if views < 100:
        issues.append("Low impressions/views — needs fresh high-CTR title, thumbnail & playlist boost")
    return issues


def _clean_and_sharpen_title(raw_title: str, niche: str, is_short: bool) -> str:
    """Remove CTR-killing episode/part/niyam numbers and keep crisp mobile-friendly (<78 char) titles."""
    cleaned = EPISODE_PREFIX_RE.sub("", (raw_title or "").strip())
    # Remove inline or trailing '(Ep 9)', '(Part 2)', '(Niyam 4)', '– Ep 1', '| Part 3'
    cleaned = re.sub(
        r"\s*\(\s*(?:ep(?:isode)?\.?|part|niyam|नियम|भाग)\s*#?\d+\s*\)",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\s*[\|\-–—]\s*(?:ep(?:isode)?\.?\s*\d+|part\s*\d+|niyam\s*\d+|deep\s*explains)\s*$",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -|:—–")
    if not cleaned:
        cleaned = raw_title.strip() or "असली सच समझिए — Deep Explains"

    # Tighten overly long titles (>76 chars) so mobile viewers see the full curiosity hook
    if len(cleaned) > 76 and "|" in cleaned:
        left_part, right_part = [p.strip() for p in cleaned.split("|", 1)]
        if len(left_part) >= 24:
            # Keep short brand/book tag if it fits under 76 chars
            short_right = right_part.replace("How to Attract Money Hindi", "Joseph Murphy Hindi").replace(
                "Richest Man in Babylon Hindi", "Babylon Rule Hindi"
            )
            cleaned = f"{left_part} | {short_right}" if len(f"{left_part} | {short_right}") <= 76 else left_part

    # If title lacks punctuation punch & is short, add clear honest Hindi explainer hook
    has_hook = any(ch in cleaned for ch in ("?", "!", "₹", "%", "|", "—", ":"))
    if len(cleaned) < 42 and not has_hook:
        suffix = " — असली गणित समझो!" if niche == "finance" else " — असली सच जानिए!"
        if len(cleaned) + len(suffix) <= 78:
            cleaned = f"{cleaned}{suffix}"

    if is_short and "#shorts" not in cleaned.lower():
        if len(cleaned) + 8 <= 95:
            cleaned = f"{cleaned} #Shorts"

    return cleaned[:95].strip()


def _build_optimized_description(
    new_title: str,
    old_description: str,
    niche: str,
    is_short: bool,
) -> str:
    """Build SEO-rich, YPP-safe Hindi description while preserving useful original notes."""
    clean_old = (old_description or "").strip()
    # Keep first ~260 chars of original description if meaningful and not already our template
    orig_excerpt = ""
    if clean_old and "Deep Explains" not in clean_old[:120] and len(clean_old) > 25:
        first_para = clean_old.split("\n\n")[0].strip()
        if len(first_para) > 20 and first_para.lower() != new_title.lower():
            orig_excerpt = first_para[:280]

    if niche == "finance":
        hook_line = f"{new_title.replace('#Shorts', '').strip()} — आसान हिंदी में पूरा सच और असली गणित समझिए!"
        bullets = (
            "इस वीडियो में आप जानेंगे:\n"
            "• असली डेटा और आसान हिंदी गणित जो ज़्यादातर लोग नज़रअंदाज़ कर देते हैं\n"
            "• आम गलतियाँ जिनसे आपका पैसा और समय बच सकता है\n"
            "• तुरंत लागू करने योग्य स्मार्ट नियम"
        )
        cta = "💬 इस टॉपिक पर आपका क्या अनुभव रहा? कमेंट में ज़रूर बताएं और ऐसे ही आसान हिंदी Finance Explainers के लिए Deep Explains को Subscribe करें!"
        disclaimer = "⚠️ Disclaimer: यह वीडियो केवल शिक्षा और सामान्य जानकारी के लिए है, व्यक्तिगत वित्तीय या निवेश सलाह नहीं।"
        hashtags = (
            "#PersonalFinanceHindi #DeepExplains #MoneyTipsIndia #FinancialLiteracy #Shorts"
            if is_short
            else "#PersonalFinanceHindi #DeepExplains #MoneyTipsIndia #FinancialLiteracy #WealthBuilding"
        )
    else:
        hook_line = f"{new_title.replace('#Shorts', '').strip()} — पूरा सच आसान और स्पष्ट हिंदी में!"
        bullets = (
            "इस वीडियो में जानें:\n"
            "• इस विषय के पीछे का असली कारण और महत्वपूर्ण तथ्य\n"
            "• आसान हिंदी विश्लेषण जिसे हर कोई मिनटों में समझ सके"
        )
        cta = "💬 आपको इस विषय का कौन सा हिस्सा सबसे रोचक लगा? कमेंट में बताएं और Deep Explains को Subscribe करें!"
        disclaimer = "⚠️ Disclaimer: यह वीडियो केवल शैक्षिक और सामान्य जानकारी के उद्देश्य से बनाया गया है।"
        hashtags = (
            "#DeepExplains #HindiExplainer #FactsInHindi #KnowledgeHindi #Shorts"
            if is_short
            else "#DeepExplains #HindiExplainer #MysteryInHindi #KnowledgeHindi #DocumentaryHindi"
        )

    parts = [hook_line]
    if orig_excerpt:
        parts.append(orig_excerpt)
    parts += [bullets, cta, disclaimer, hashtags]
    return "\n\n".join(parts)[:4800]


def _build_optimized_tags(new_title: str, existing_tags: list[str], niche: str, is_short: bool) -> list[str]:
    base_tags = (
        [
            "deep explains",
            "personal finance hindi",
            "money tips india",
            "financial literacy hindi",
            "middle class money",
            "saving tips hindi",
            "investment hindi",
            "indian finance",
        ]
        if niche == "finance"
        else [
            "deep explains",
            "hindi explainer",
            "facts in hindi",
            "hindi documentary",
            "knowledge hindi",
            "amazing facts hindi",
            "indian explainer",
        ]
    )
    if is_short:
        base_tags += ["youtube shorts hindi", "shorts india", "finance shorts" if niche == "finance" else "hindi shorts"]

    # Extract meaningful keywords from the title
    words = [w.strip(".,?!'\"()[]₹:-—|") for w in new_title.replace("#Shorts", "").split()]
    title_phrases = [w for w in words if len(w) >= 3][:4]

    merged: list[str] = []
    seen: set[str] = set()
    for t in [*existing_tags, *base_tags, *title_phrases]:
        clean = str(t).strip()
        if not clean or len(clean) > 40:
            continue
        k = clean.lower()
        if k not in seen:
            seen.add(k)
            merged.append(clean)
        if len(merged) >= 15:
            break
    return merged


def _build_thumbnail_episode_stub(video_id: str, title: str, niche: str) -> dict[str, Any]:
    """Build a thumbnail spec so `generate_thumbnail_svg` renders a sharp photo-backed 1280x720 PNG."""
    clean_t = title.replace("#Shorts", "").strip()
    # Split cleanly into short bold top headline + gold punchline
    words = clean_t.split()
    line1 = " ".join(words[:3]) if len(words) >= 4 else clean_t[:22]
    line2 = " ".join(words[3:7]) if len(words) >= 4 else ("असली गणित समझो!" if niche == "finance" else "असली सच जानिए!")
    line1 = line1[:22]
    line2 = line2[:26]

    if niche == "finance":
        badge = "MONEY TRUTH INDIA"
        m_left = {"label": "COMMON MISTAKE", "value": "LOSS", "tone": "danger"}
        m_right = {"label": "SMART MOVE", "value": "SAVE", "tone": "safe"}
    else:
        badge = "DEEP EXPLAINS"
        m_left = {"label": "MYTH", "value": "FAKE?", "tone": "danger"}
        m_right = {"label": "REALITY", "value": "FACT", "tone": "gold"}

    return {
        "episode_id": f"opt-{video_id}",
        "title": clean_t,
        "thumbnail": {
            "badge": badge,
            "headline": line1,
            "subheadline": line2,
            "metric_left": m_left,
            "metric_right": m_right,
        },
    }


def fetch_full_channel_videos(youtube: Any, max_results: int = 100) -> list[dict[str, Any]]:
    """Fetch complete snippet, statistics, contentDetails & status for all videos on the channel."""
    ch_resp = youtube.channels().list(part="contentDetails,snippet,statistics", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        return []
    uploads_pl = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not uploads_pl:
        return []

    vid_ids: list[str] = []
    page_token: str | None = None
    while len(vid_ids) < max_results:
        pl_resp = (
            youtube.playlistItems()
            .list(
                part="contentDetails",
                playlistId=uploads_pl,
                maxResults=min(50, max_results - len(vid_ids)),
                pageToken=page_token,
            )
            .execute()
        )
        for it in pl_resp.get("items", []):
            vid = str(it.get("contentDetails", {}).get("videoId", ""))
            if vid:
                vid_ids.append(vid)
        page_token = pl_resp.get("nextPageToken")
        if not page_token:
            break

    full_videos: list[dict[str, Any]] = []
    for i in range(0, len(vid_ids), 50):
        batch = vid_ids[i : i + 50]
        v_resp = (
            youtube.videos()
            .list(part="snippet,statistics,contentDetails,status", id=",".join(batch))
            .execute()
        )
        for v in v_resp.get("items", []):
            snip = v.get("snippet", {})
            stats = v.get("statistics", {})
            cd = v.get("contentDetails", {})
            st = v.get("status", {})
            title = str(snip.get("title", ""))
            desc = str(snip.get("description", ""))
            tags = list(snip.get("tags", []) or [])
            dur_sec = parse_iso8601_duration_seconds(str(cd.get("duration", "")))
            niche = detect_video_niche(title, desc, tags)
            rec = {
                "video_id": str(v.get("id", "")),
                "url": f"https://www.youtube.com/watch?v={v.get('id', '')}",
                "title": title,
                "description": desc,
                "tags": tags,
                "category_id": str(snip.get("categoryId", "")),
                "default_language": str(snip.get("defaultLanguage", "")),
                "default_audio_language": str(snip.get("defaultAudioLanguage", "")),
                "published_at": str(snip.get("publishedAt", "")),
                "duration_seconds": dur_sec,
                "is_short": 0 < dur_sec <= 65,
                "privacy_status": str(st.get("privacyStatus", "")),
                "views": int(stats.get("viewCount", 0) or 0),
                "likes": int(stats.get("likeCount", 0) or 0),
                "comments": int(stats.get("commentCount", 0) or 0),
                "niche": niche,
            }
            rec["diagnosis"] = diagnose_video_low_views(rec)
            full_videos.append(rec)
    return full_videos


def optimize_old_channel_videos(
    youtube: Any,
    skip_video_ids: set[str] | None = None,
    execute: bool = False,
    update_thumbnails: bool = True,
    assign_playlists: bool = True,
) -> dict[str, Any]:
    """Audit all channel videos and upgrade SEO metadata, thumbnails & playlists on older posts."""
    skip_ids = {s.strip() for s in (skip_video_ids or set()) if s.strip()}
    videos = fetch_full_channel_videos(youtube, max_results=100)

    report_items: list[dict[str, Any]] = []
    updated_count = 0
    thumbnails_updated = 0
    playlists_linked = 0
    errors: list[dict[str, str]] = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        for v in videos:
            vid = v["video_id"]
            if vid in skip_ids:
                report_items.append({**v, "action": "skipped_recently_upgraded"})
                continue
            if v["niche"] == "off_niche":
                report_items.append({**v, "action": "flagged_off_niche_review"})
                continue

            new_title = _clean_and_sharpen_title(v["title"], v["niche"], v["is_short"])
            new_desc = _build_optimized_description(new_title, v["description"], v["niche"], v["is_short"])
            new_tags = _build_optimized_tags(new_title, v["tags"], v["niche"], v["is_short"])

            entry: dict[str, Any] = {
                "video_id": vid,
                "url": v["url"],
                "views": v["views"],
                "likes": v["likes"],
                "duration_seconds": v["duration_seconds"],
                "is_short": v["is_short"],
                "privacy_status": v["privacy_status"],
                "niche": v["niche"],
                "diagnosis": v["diagnosis"],
                "old_title": v["title"],
                "new_title": new_title,
                "new_tags_count": len(new_tags),
                "action": "dry_run_planned",
                "thumbnail_status": "planned",
                "playlist_status": "skipped_non_finance",
            }

            if execute:
                try:
                    youtube.videos().update(
                        part="snippet",
                        body={
                            "id": vid,
                            "snippet": {
                                "title": new_title,
                                "description": new_desc,
                                "tags": new_tags,
                                "categoryId": "27",
                                "defaultLanguage": "hi",
                                "defaultAudioLanguage": "hi",
                            },
                        },
                    ).execute()
                    entry["action"] = "metadata_updated"
                    updated_count += 1
                except Exception as exc:
                    entry["action"] = "metadata_error"
                    errors.append({"video_id": vid, "step": "videos.update", "error": str(exc)})

                # Upload fresh photo-backed high-CTR 1280x720 PNG thumbnail!
                if update_thumbnails:
                    try:
                        from googleapiclient.http import MediaFileUpload

                        stub = _build_thumbnail_episode_stub(vid, new_title, v["niche"])
                        svg = generate_thumbnail_svg(stub)
                        png_path = tmp_path / f"{vid}_thumb.png"
                        render_thumbnail_png(svg, png_path)
                        media = MediaFileUpload(str(png_path), mimetype="image/png")
                        youtube.thumbnails().set(videoId=vid, media_body=media).execute()
                        entry["thumbnail_status"] = "uploaded"
                        thumbnails_updated += 1
                    except Exception as exc:
                        entry["thumbnail_status"] = f"skipped ({str(exc)[:120]})"

                # Link finance videos into matching live topic playlist
                if assign_playlists and v["niche"] == "finance":
                    try:
                        ep_stub = {
                            "episode_id": f"old-{vid}",
                            "title": new_title,
                            "tags": new_tags,
                            "description": new_desc,
                        }
                        pl_res = add_video_to_topic_playlist(
                            youtube=youtube,
                            video_id=vid,
                            episode=ep_stub,
                            privacy_status="public",
                        )
                        entry["playlist_status"] = pl_res.get("playlist_status", "unknown")
                        entry["playlist_id"] = pl_res.get("playlist_id")
                        entry["playlist_title"] = pl_res.get("playlist_title")
                        if pl_res.get("playlist_status") in {"added", "already_in_playlist"}:
                            playlists_linked += 1
                    except Exception as exc:
                        entry["playlist_status"] = f"skipped ({str(exc)[:120]})"

            report_items.append(entry)

    return {
        "status": "executed" if execute else "dry_run",
        "total_videos_on_channel": len(videos),
        "old_videos_metadata_updated": updated_count,
        "thumbnails_upgraded": thumbnails_updated,
        "playlists_linked": playlists_linked,
        "errors": errors,
        "videos": report_items,
    }


DEFAULT_CHANNEL_DESCRIPTION = """Deep Explains — भारत का आसान हिंदी Personal Finance & Money Math चैनल!

क्या आपकी सैलरी महीने की 20 तारीख़ तक ख़त्म हो जाती है? क्या Credit Card Minimum Due, Home Loan EMI, गलत Insurance या 'Guaranteed Return' स्कीम आपका पैसा चुपचाप खा रही हैं?

यहाँ हम बैंकिंग, टैक्स, निवेश और Money Psychology को असली गणित और आसान हिंदी में समझाते हैं:
• Credit Card, EMI, BNPL और Loan Traps का असली सच
• SIP, Mutual Funds, Index Funds और ₹1 Crore Compounding Blueprint
• Salary Budgeting, Emergency Fund और Middle-Class Money Habits
• Income Tax, RBI, EPF, PPF, NPS और Scam Alerts (SEBI Data)
• Richest Man in Babylon व Psychology of Money का हिंदी निचोड़

रोज़ सुबह 09:00 AM IST: Mon-Tue-Thu-Fri-Sat तेज़ Shorts | Wed & Sun Deep-Dive Videos।
सही Financial Decisions के लिए अभी Subscribe करें — Deep Explains!

Disclaimer: यह चैनल केवल शिक्षा और वित्तीय जागरूकता के लिए है, SEBI-registered निवेश सलाह नहीं।"""

DEFAULT_CHANNEL_KEYWORDS = (
    '"Deep Explains" "Personal Finance Hindi" "Money Tips India" "Financial Literacy Hindi" '
    '"Credit Card Trap" "Home Loan EMI Hindi" "SIP Mutual Funds Hindi" "Middle Class Finance India" '
    '"Tax Saving India" "Scam Alert India" "SEBI RBI Rules Hindi" "Wealth Building Hindi" '
    '"Richest Man in Babylon Hindi" "Psychology of Money Hindi" "Finance Shorts India"'
)


def optimize_channel_branding(
    youtube: Any,
    description: str = DEFAULT_CHANNEL_DESCRIPTION,
    keywords: str = DEFAULT_CHANNEL_KEYWORDS,
    country: str = "IN",
    default_language: str = "hi",
    trailer_video_id: str | None = None,
    banner_image_path: str | Path | None = None,
    execute: bool = False,
) -> dict[str, Any]:
    """Inspect current YouTube channel description/keywords/avatar/banner and upgrade branding live."""
    ch_resp = youtube.channels().list(part="id,snippet,brandingSettings,statistics", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        raise RuntimeError("No authenticated YouTube channel found for current OAuth token.")

    ch = items[0]
    ch_id = str(ch["id"])
    snip = ch.get("snippet", {})
    stats = ch.get("statistics", {})
    branding = ch.get("brandingSettings", {})
    ch_brand = dict(branding.get("channel", {}))
    img_brand = dict(branding.get("image", {}))
    thumbs = snip.get("thumbnails", {})
    avatar_url = str(
        (thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}).get("url", "")
    )
    old_banner_url = str(img_brand.get("bannerExternalUrl", ""))

    before = {
        "channel_id": ch_id,
        "title": str(snip.get("title", "")),
        "handle": str(snip.get("customUrl", "")),
        "subscribers": int(stats.get("subscriberCount", 0) or 0),
        "total_views": int(stats.get("viewCount", 0) or 0),
        "video_count": int(stats.get("videoCount", 0) or 0),
        "description": str(ch_brand.get("description") or snip.get("description") or ""),
        "keywords": str(ch_brand.get("keywords", "")),
        "country": str(ch_brand.get("country") or snip.get("country") or ""),
        "default_language": str(ch_brand.get("defaultLanguage") or snip.get("defaultLanguage") or ""),
        "unsubscribed_trailer": str(ch_brand.get("unsubscribedTrailer", "")),
        "profile_picture_url": avatar_url,
        "banner_external_url": old_banner_url,
    }

    diagnosis: list[str] = []
    if len(before["description"].strip()) < 200:
        diagnosis.append("Channel description is empty or too short (<200 chars) — hurts YouTube niche indexing")
    if "finance" not in before["description"].lower() and "पैसा" not in before["description"]:
        diagnosis.append("Channel description missing core Personal Finance / Hindi money keywords")
    if len(before["keywords"].strip()) < 40:
        diagnosis.append("Channel keywords are empty/weak — YouTube cannot strongly classify channel niche")
    if before["country"].upper() != "IN":
        diagnosis.append(f"Channel country is '{before['country'] or 'unset'}' instead of India (IN)")
    if not before["default_language"].lower().startswith("hi"):
        diagnosis.append(f"Channel defaultLanguage is '{before['default_language'] or 'unset'}' instead of Hindi (hi)")
    if not before["unsubscribed_trailer"]:
        diagnosis.append("No channel trailer set for new unsubscribed visitors")
    if not old_banner_url:
        diagnosis.append("No custom channel banner image set — channel homepage looks unbranded")

    updated_channel_brand = {
        "title": before["title"] or "Deep Explains",
        "description": description.strip()[:990],
        "keywords": keywords.strip()[:480],
        "country": country,
        "defaultLanguage": default_language,
    }
    if trailer_video_id:
        updated_channel_brand["unsubscribedTrailer"] = trailer_video_id
    elif before["unsubscribed_trailer"]:
        updated_channel_brand["unsubscribedTrailer"] = before["unsubscribed_trailer"]

    uploaded_banner_url = ""
    banner_status = "unchanged"
    status = "dry_run"
    error_msg: str | None = None

    if execute:
        branding_payload: dict[str, Any] = {"channel": updated_channel_brand}

        if banner_image_path:
            bpath = Path(banner_image_path)
            if bpath.exists():
                try:
                    from googleapiclient.http import MediaFileUpload

                    mime = "image/png" if bpath.suffix.lower() == ".png" else "image/jpeg"
                    b_resp = youtube.channelBanners().insert(
                        media_body=MediaFileUpload(str(bpath), mimetype=mime, resumable=False),
                    ).execute()
                    uploaded_banner_url = str(b_resp.get("url", ""))
                    if uploaded_banner_url:
                        branding_payload["image"] = {"bannerExternalUrl": uploaded_banner_url}
                        banner_status = "uploaded_and_linked"
                    else:
                        banner_status = "insert_returned_empty_url"
                except Exception as bexc:
                    banner_status = f"upload_error: {bexc}"
            else:
                banner_status = f"file_not_found: {bpath}"

        try:
            youtube.channels().update(
                part="brandingSettings",
                body={
                    "id": ch_id,
                    "brandingSettings": branding_payload,
                },
            ).execute()
            status = "updated"
        except Exception as exc:
            fallback_payload: dict[str, Any] = {
                "channel": {
                    "title": before["title"] or "Deep Explains",
                    "description": description.strip()[:990],
                    "keywords": keywords.strip()[:480],
                    "country": country,
                }
            }
            if uploaded_banner_url:
                fallback_payload["image"] = {"bannerExternalUrl": uploaded_banner_url}
            try:
                youtube.channels().update(
                    part="brandingSettings",
                    body={"id": ch_id, "brandingSettings": fallback_payload},
                ).execute()
                status = "updated_core_branding"
                error_msg = f"Note: primary update returned ({exc}); core branding+banner updated cleanly."
            except Exception as exc2:
                status = "error"
                error_msg = f"{exc} | {exc2}"

    return {
        "status": status,
        "banner_status": banner_status,
        "uploaded_banner_url": uploaded_banner_url,
        "before": before,
        "diagnosis": diagnosis,
        "after": {**updated_channel_brand, "bannerExternalUrl": uploaded_banner_url or old_banner_url},
        "error": error_msg,
    }


# ---------------------------------------------------------------------------
# Connected Series Binge-Chain Cross-Linking & Ordered Series Playlists
# ---------------------------------------------------------------------------

CONNECTED_SERIES: dict[str, dict[str, Any]] = {
    "joseph-murphy": {
        "playlist_title": "Joseph Murphy: How to Attract Money Hindi — Complete Series (Part 1 to 3)",
        "playlist_description": (
            "Joseph Murphy की मशहूर किताब 'How to Attract Money' के सभी 3 पार्ट सही क्रम में (Part 1 से Part 3) — "
            "आसान हिंदी में! Law of Attraction का असली सच, जलन से बाहर निकलना और 30-Day Money Reset Plan। #DeepExplains"
        ),
        "series_heading": "📚 Joseph Murphy — How to Attract Money (पूरी सीरीज़ सही क्रम में देखें)",
        "episodes": [
            ("e2WVjDukvAo", "Part 1", "सिर्फ सोचने से पैसा आता है? Law of Attraction का सच"),
            ("Ax4DU_AzVxY", "Part 2", "दूसरों की Success से जलन होती है? Joseph Murphy का जवाब"),
            ("I97vx1A6qME", "Part 3", "कर्ज़ और खर्चों से परेशान? 30-Day Money Reset Plan"),
        ],
        "bridge_next": ("iGAzbhCIqGo", "अगली सीरीज़ शुरू करें: सैलरी महीने के आख़िर तक क्यों खत्म हो जाती है? (Babylon Ep 1)"),
    },
    "babylon": {
        "playlist_title": "The Richest Man in Babylon Hindi — Complete Series (Ep 1 to 9)",
        "playlist_description": (
            "दुनिया की सबसे मशहूर पैसे की किताब 'The Richest Man in Babylon' की पूरी 9-Episode हिंदी सीरीज़ सही क्रम में "
            "(Episode 1 से Episode 9) — भारतीय रुपये (₹), सैलरी, EMI, Credit Card और निवेश के असली गणित के साथ! #DeepExplains"
        ),
        "series_heading": "📚 The Richest Man in Babylon Hindi (पूरी 9-Episode सीरीज़ सही क्रम में देखें)",
        "episodes": [
            ("iGAzbhCIqGo", "Ep 1", "सैलरी महीने के आख़िर तक क्यों खत्म हो जाती है?"),
            ("pGXTZVqCPEk", "Ep 2", "हर खर्च \"ज़रूरी\" क्यों लगता है? (Niyam 2)"),
            ("cBvQT5-Mk0I", "Ep 3", "10 साल देर = लाखों का नुक़सान? (Niyam 3)"),
            ("SI_rIVo8zV4", "Ep 4", "'गारंटीड 4% महीना' सच या धोखा? (Niyam 4)"),
            ("jE6cXyqGaqE", "Ep 5", "₹3,000 भरे, कर्ज़ ₹900 ही घटा? (Credit Card Trap)"),
            ("l2HSYtVA020", "Ep 6", "₹18,000 किराया या ₹34,713 EMI? (Rent vs Buy Math)"),
            ("FknzK-kAo4A", "Ep 7", "आज के ₹30,000, 25 साल बाद कितने? (Inflation Truth)"),
            ("V12cFB1vAGs", "Ep 8", "₹2,000 का कोर्स कमाई बढ़ाएगा? (Skill ROI Math)"),
            ("Fo_pBFxDmsE", "Ep 9", "पाँच सुनहरे नियम आज भी काम करते हैं? (Finale)"),
        ],
        "bridge_next": ("HFl7PByQCUA", "अगला Flagship वीडियो देखें: ₹40,000 Salary में बचत ₹0? Indian Middle-Class के 5 छिपे Money Traps"),
    },
}

STANDALONE_CROSS_LINKS: dict[str, list[tuple[str, str]]] = {
    "93RB8wrXTWk": [
        ("🎬 पूरा Deep-Dive वीडियो देखें (Credit Card Debt Math)", "jE6cXyqGaqE"),
        ("🔥 अगला Short देखें (₹50L घर = ₹93L EMI Shock)", "64hIaMjDk4w"),
        ("🏆 Flagship Deep-Dive (Middle-Class के 5 Money Traps)", "HFl7PByQCUA"),
    ],
    "64hIaMjDk4w": [
        ("🎬 पूरा Deep-Dive वीडियो देखें (₹18,000 किराया या ₹34,713 EMI?)", "l2HSYtVA020"),
        ("🔥 पिछला Short देखें (₹60,000 Credit Card Minimum Due Trap)", "93RB8wrXTWk"),
        ("🏆 Flagship Deep-Dive (Middle-Class के 5 Money Traps)", "HFl7PByQCUA"),
    ],
    "HFl7PByQCUA": [
        ("1️⃣ Trap #1 Deep-Dive — सैलरी महीने के आख़िर तक क्यों खत्म हो जाती है?", "iGAzbhCIqGo"),
        ("2️⃣ Trap #2 Deep-Dive — Credit Card ₹3,000 भरे, कर्ज़ ₹900 ही घटा?", "jE6cXyqGaqE"),
        ("3️⃣ Trap #3 Deep-Dive — ₹18,000 किराया या ₹34,713 EMI?", "l2HSYtVA020"),
        ("4️⃣ Trap #4 Deep-Dive — 'गारंटीड 4% महीना' सच या धोखा?", "SI_rIVo8zV4"),
        ("5️⃣ Trap #5 Deep-Dive — पाँच सुनहरे नियम आज भी काम करते हैं?", "Fo_pBFxDmsE"),
    ],
}


def _extract_youtube_links(text: str) -> list[str]:
    return re.findall(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[A-Za-z0-9_-]+|youtu\.be/[A-Za-z0-9_-]+|youtube\.com/playlist\?list=[A-Za-z0-9_-]+)", text or "")


def _ensure_ordered_series_playlist(
    youtube: Any,
    playlist_title: str,
    playlist_description: str,
    ordered_video_ids: list[str],
    existing_playlists: dict[str, str],
    execute: bool,
) -> dict[str, Any]:
    """Create (or reuse) a dedicated ordered series playlist and enforce exact 1..N video sequence."""
    pl_id = existing_playlists.get(playlist_title.strip().lower(), "")
    created = False

    if not pl_id and execute:
        resp = youtube.playlists().insert(
            part="snippet,status",
            body={
                "snippet": {
                    "title": playlist_title,
                    "description": playlist_description,
                },
                "status": {"privacyStatus": "public"},
            },
        ).execute()
        pl_id = str(resp.get("id", ""))
        created = True
        if pl_id:
            existing_playlists[playlist_title.strip().lower()] = pl_id

    if not pl_id:
        return {"playlist_id": "", "url": "", "created": False, "items_ordered": 0}

    # Fetch existing playlistItems in order
    current_items: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        p_resp = youtube.playlistItems().list(
            part="id,snippet",
            playlistId=pl_id,
            maxResults=50,
            pageToken=page_token,
        ).execute()
        current_items.extend(p_resp.get("items", []))
        page_token = p_resp.get("nextPageToken")
        if not page_token:
            break

    by_vid: dict[str, dict[str, Any]] = {}
    for item in current_items:
        vid = item.get("snippet", {}).get("resourceId", {}).get("videoId", "")
        if vid and vid not in by_vid:
            by_vid[vid] = item

    ordered_count = 0
    if execute:
        for pos, vid in enumerate(ordered_video_ids):
            if vid in by_vid:
                item_id = by_vid[vid]["id"]
                cur_pos = int(by_vid[vid].get("snippet", {}).get("position", -1))
                if cur_pos != pos:
                    youtube.playlistItems().update(
                        part="snippet",
                        body={
                            "id": item_id,
                            "snippet": {
                                "playlistId": pl_id,
                                "position": pos,
                                "resourceId": {"kind": "youtube#video", "videoId": vid},
                            },
                        },
                    ).execute()
                ordered_count += 1
            else:
                youtube.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": pl_id,
                            "position": pos,
                            "resourceId": {"kind": "youtube#video", "videoId": vid},
                        }
                    },
                ).execute()
                ordered_count += 1

    return {
        "playlist_id": pl_id,
        "url": f"https://www.youtube.com/playlist?list={pl_id}",
        "created": created,
        "items_ordered": ordered_count,
    }


def build_connected_series_description(
    video_id: str,
    title: str,
    existing_description: str,
    series_playlists: dict[str, str],
) -> tuple[str, list[str]]:
    """Build a crisp description with Previous/Next + Complete Ordered Series links right at the top."""
    # Check if video belongs to a numbered series
    for series_key, sdata in CONNECTED_SERIES.items():
        eps: list[tuple[str, str, str]] = sdata["episodes"]
        idx = next((i for i, ep in enumerate(eps) if ep[0] == video_id), None)
        if idx is not None:
            prev_ep = eps[idx - 1] if idx > 0 else None
            next_ep = eps[idx + 1] if idx + 1 < len(eps) else None
            pl_url = series_playlists.get(series_key, "")
            bridge_id, bridge_label = sdata["bridge_next"]

            lines: list[str] = [
                f"{title}",
                "",
            ]
            linked_ids: list[str] = []

            if next_ep:
                lines.append(f"➡️ अगला वीडियो ज़रूर देखें ({next_ep[1]}): https://www.youtube.com/watch?v={next_ep[0]}")
                lines.append(f"   ({next_ep[2]})")
                linked_ids.append(next_ep[0])
            else:
                lines.append(f"➡️ {bridge_label}: https://www.youtube.com/watch?v={bridge_id}")
                linked_ids.append(bridge_id)

            if prev_ep:
                lines.append(f"⬅️ पिछला वीडियो ({prev_ep[1]}): https://www.youtube.com/watch?v={prev_ep[0]}")
                linked_ids.append(prev_ep[0])

            if pl_url:
                lines.append(f"▶️ पूरी सीरीज़ एक साथ देखें (Playlist): {pl_url}")

            lines += ["", sdata["series_heading"] + ":"]
            for ep_id, ep_label, ep_short_title in eps:
                marker = "  👈 (आप अभी यह देख रहे हैं)" if ep_id == video_id else ""
                lines.append(f"• {ep_label}: {ep_short_title} — https://www.youtube.com/watch?v={ep_id}{marker}")
                if ep_id != video_id and ep_id not in linked_ids:
                    linked_ids.append(ep_id)

            # Cross-link the other series too!
            other_key = "babylon" if series_key == "joseph-murphy" else "joseph-murphy"
            other_pl = series_playlists.get(other_key, "")
            if other_pl:
                other_name = "The Richest Man in Babylon (9-Ep Hindi Series)" if other_key == "babylon" else "Joseph Murphy: How to Attract Money (3-Part Hindi Series)"
                lines += ["", f"🔥 दूसरी Popular सीरीज़ — {other_name}: {other_pl}"]

            lines += [
                "",
                "इस वीडियो में हमने भारतीय रुपये (₹), सैलरी, EMI, SIP और Personal Finance के असली गणित को आसान हिंदी में समझाया है।",
                "रोज़ सुबह 09:00 AM IST नए Money Math Shorts और Deep-Dive Videos के लिए Subscribe करें — @DeepExplainsOfficial!",
                "",
                "Disclaimer: यह वीडियो केवल शिक्षा और वित्तीय जागरूकता के लिए है, SEBI-registered निवेश सलाह नहीं।",
                "",
                "#DeepExplains #PersonalFinanceIndia #HindiFinance #MoneyTipsHindi #FinancialLiteracyIndia",
            ]
            return "\n".join(lines)[:4900], linked_ids

    # Check standalone upgraded Shorts / Flagship videos
    if video_id in STANDALONE_CROSS_LINKS:
        cross_list = STANDALONE_CROSS_LINKS[video_id]
        # Strip any prior cross-link section if re-run idempotently
        marker_hdr = "🔗 जुड़े हुए वीडियो ज़रूर देखें (Watch Next):"
        base = existing_description.split(marker_hdr)[0].strip()
        block: list[str] = [marker_hdr]
        linked_ids = []
        for label, target_id in cross_list:
            block.append(f"• {label}: https://www.youtube.com/watch?v={target_id}")
            linked_ids.append(target_id)
        if series_playlists.get("babylon"):
            block.append(f"📚 Richest Man in Babylon पूरी सीरीज़ (Ep 1→9): {series_playlists['babylon']}")
        if series_playlists.get("joseph-murphy"):
            block.append(f"📚 Joseph Murphy पूरी सीरीज़ (Part 1→3): {series_playlists['joseph-murphy']}")

        combined = f"{base}\n\n" + "\n".join(block)
        return combined[:4900], linked_ids

    return existing_description, []


def link_connected_series_videos(
    youtube: Any,
    execute: bool = False,
) -> dict[str, Any]:
    """Audit sequence & cross-links of all connected channel videos, enforce ordered series playlists & update descriptions live."""
    videos = fetch_full_channel_videos(youtube)
    by_id = {v["video_id"]: v for v in videos}

    # Fetch live existing playlists
    existing_playlists: dict[str, str] = {}
    page_token: str | None = None
    while True:
        resp = youtube.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=page_token).execute()
        for item in resp.get("items", []):
            title_key = str(item.get("snippet", {}).get("title", "")).strip().lower()
            if title_key:
                existing_playlists[title_key] = str(item["id"])
        page_token = resp.get("nextPageToken")
        if not page_token:
            break

    # 1. Ensure 2 dedicated ordered series playlists (exact sequence 1..3 and 1..9)
    series_playlist_results: dict[str, Any] = {}
    series_playlist_urls: dict[str, str] = {}
    for skey, sdata in CONNECTED_SERIES.items():
        ordered_ids = [ep[0] for ep in sdata["episodes"] if ep[0] in by_id]
        try:
            pl_res = _ensure_ordered_series_playlist(
                youtube=youtube,
                playlist_title=sdata["playlist_title"],
                playlist_description=sdata["playlist_description"],
                ordered_video_ids=ordered_ids,
                existing_playlists=existing_playlists,
                execute=execute,
            )
        except Exception as plexc:
            pl_res = {"playlist_id": "", "url": "", "created": False, "items_ordered": 0, "error": str(plexc)}
        series_playlist_results[skey] = pl_res
        if pl_res.get("url"):
            series_playlist_urls[skey] = pl_res["url"]

    # 2. Audit BEFORE cross-links & update ALL 15 connected videos' descriptions live
    target_order: list[tuple[str, str, str]] = []
    for skey, sdata in CONNECTED_SERIES.items():
        for ep_id, ep_label, _ in sdata["episodes"]:
            target_order.append((ep_id, skey, ep_label))
    for vid in ("93RB8wrXTWk", "64hIaMjDk4w", "HFl7PByQCUA"):
        target_order.append((vid, "money-math-flagship", "Short/Flagship"))

    updated_count = 0
    errors: list[str] = []
    audit_rows: list[dict[str, Any]] = []

    for vid, series_name, label in target_order:
        v = by_id.get(vid)
        if not v:
            audit_rows.append({"video_id": vid, "series": series_name, "label": label, "status": "not_found_on_channel"})
            continue

        old_desc = v["description"]
        before_links = _extract_youtube_links(old_desc)
        new_desc, added_targets = build_connected_series_description(
            video_id=vid,
            title=v["title"],
            existing_description=old_desc,
            series_playlists=series_playlist_urls,
        )
        after_links = _extract_youtube_links(new_desc)

        status = "dry_run"
        if execute:
            snippet_body: dict[str, Any] = {
                "title": v["title"],
                "description": new_desc,
                "tags": v["tags"] or _build_optimized_tags(v["title"], [], "finance", bool(v.get("is_short"))),
                "categoryId": v["category_id"] or "27",
                "defaultLanguage": v["default_language"] or "hi",
                "defaultAudioLanguage": v["default_audio_language"] or "hi",
            }
            try:
                youtube.videos().update(part="snippet", body={"id": vid, "snippet": snippet_body}).execute()
                updated_count += 1
                status = "linked_live"
            except Exception as exc:
                status = f"error: {exc}"
                errors.append(f"{vid}: {exc}")

        audit_rows.append(
            {
                "video_id": vid,
                "series": series_name,
                "label": label,
                "title": v["title"],
                "published_at": v["published_at"],
                "before_links_count": len(before_links),
                "after_links_count": len(after_links),
                "linked_targets": added_targets,
                "status": status,
            }
        )

    return {
        "status": "executed" if execute else "dry_run",
        "series_playlists": series_playlist_results,
        "videos_linked": updated_count,
        "errors": errors,
        "videos": audit_rows,
    }
