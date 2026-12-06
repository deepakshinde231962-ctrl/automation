"""Audio-Matched Editorial Visual Selector for Deep Explains Videos & Thumbnails.

Ensures EVERY scene in EVERY episode (all Shorts & Long-Form, including all 73 daily
autopilot topics) gets a crisp, photorealistic, 100% original royalty-free editorial
image matched directly to that scene's Hindi/English spoken narration & topic.
"""

from __future__ import annotations

import base64
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from deep_explains.security import ROOT_DIR

SCENE_IMAGES_DIR = ROOT_DIR / "assets" / "scene_images"

# Curated editorial photograph catalog + bilingual (Hindi + English) semantic triggers
VISUAL_CATALOG: list[tuple[str, tuple[str, ...]]] = [
    (
        "credit_card_debt.jpg",
        (
            "credit card",
            "क्रेडिट कार्ड",
            "minimum due",
            "मिनिमम",
            "bill",
            "बिल",
            "42%",
            "42 प्रतिशत",
            "bnpl",
            "personal loan",
            "पर्सनल लोन",
            "debt",
            "कर्ज़",
            "कर्ज",
            "cibil",
            "सिबिल",
            "interest",
            "ब्याज",
            "grace period",
        ),
    ),
    (
        "emi_home_rent.jpg",
        (
            "emi",
            "ईएमआई",
            "home loan",
            "होम लोन",
            "rent",
            "किराया",
            "घर",
            "flat",
            "property",
            "प्रॉपर्टी",
            "real estate",
            "car loan",
            "कार लोन",
            "house",
            "मकान",
            "down payment",
        ),
    ),
    (
        "scam_red_alert.jpg",
        (
            "scam",
            "स्कैम",
            "fraud",
            "फ्रॉड",
            "ponzi",
            "पोंजी",
            "telegram",
            "टेलीग्राम",
            "guaranteed",
            "गारंटीड",
            "trap",
            "जाल",
            "f&o",
            "एफ एंड ओ",
            "loss",
            "घाटा",
            "91%",
            "alert",
            "चेतावनी",
            "fake",
            "फर्जी",
            "phishing",
            "otp",
            "upi",
            "cyber",
            "digital arrest",
        ),
    ),
    (
        "stock_sip_wealth.jpg",
        (
            "sip",
            "एसआईपी",
            "mutual fund",
            "म्यूचुअल फंड",
            "index fund",
            "nifty",
            "निफ्टी",
            "sensex",
            "compounding",
            "चक्रवृद्धि",
            "wealth",
            "करोड़",
            "crore",
            "invest",
            "निवेश",
            "stock",
            "शेयर",
            "equity",
            "portfolio",
            "return",
            "रिटर्न",
            "cagr",
            "step-up",
            "elss",
        ),
    ),
    (
        "tax_govt_rbi.jpg",
        (
            "rbi",
            "आरबीआई",
            "आर बी आई",
            "sebi",
            "सेबी",
            "tax",
            "टैक्स",
            "itr",
            "income tax",
            "ppf",
            "nps",
            "epf",
            "epfo",
            "govt",
            "सरकार",
            "government",
            "rule",
            "नियम",
            "रजिस्टर्ड",
            "registered",
            "pension",
            "retirement",
            "रिटायरमेंट",
            "80c",
            "regime",
            "sukanya",
            "budget",
            "बजट",
        ),
    ),
    (
        "middle_class_family.jpg",
        (
            "middle class",
            "मिडिल क्लास",
            "family",
            "परिवार",
            "शादी",
            "wedding",
            "children",
            "बच्चों",
            "education",
            "lifestyle",
            "लाइफस्टाइल",
            "home budget",
            "घर का बजट",
            "खर्च",
            "expense",
            "inflation",
            "महंगाई",
            "save",
            "बचत",
            "बचाना",
            "50/30/20",
            "emergency fund",
            "इमरजेंसी",
        ),
    ),
    (
        "salary_paycheck.jpg",
        (
            "salary",
            "सैलरी",
            "ctc",
            "in-hand",
            "job",
            "नौकरी",
            "paycheck",
            "appraisal",
            "increment",
            "layoff",
            "income",
            "कमाई",
            "महीने",
            "monthly",
            "30,000",
            "50,000",
            "1 lakh",
            "career",
            "freelance",
            "side income",
        ),
    ),
    (
        "insurance_hospital.jpg",
        (
            "insurance",
            "इंश्योरेंस",
            "बीमा",
            "health",
            "हेल्थ",
            "hospital",
            "अस्पताल",
            "medical",
            "term plan",
            "टर्म प्लान",
            "ulip",
            "यूलिप",
            "lic",
            "claim",
            "क्लेम",
            "policy",
            "पॉलिसी",
            "endowment",
            "mediclaim",
        ),
    ),
    (
        "money_psychology_books.jpg",
        (
            "psychology",
            "साइकोलॉजी",
            "book",
            "किताब",
            "habit",
            "आदत",
            "mindset",
            "सोच",
            "rich dad",
            "morgan housel",
            "babylon",
            "atomic",
            "lesson",
            "नियम याद",
            "सबक",
            "subscribe",
            "सब्सक्राइब",
            "deep explains",
            "checklist",
            "3 सवाल",
            "3 नियम",
            "फैसला",
            "समझदारी",
        ),
    ),
    (
        "indian_rupee_cash.jpg",
        (
            "rupee",
            "रुपये",
            "₹",
            "cash",
            "पैसा",
            "पैसे",
            "bank",
            "बैंक",
            "fd",
            "एफडी",
            "rd",
            "saving account",
            "gold",
            "गोल्ड",
            "सोना",
            "sgb",
            "lakh",
            "लाख",
            "हज़ार",
            "हजार",
            "500",
        ),
    ),
]

# Guaranteed varied fallback rotation by layout so scenes ALWAYS visually evolve
LAYOUT_FALLBACK_ORDER: dict[str, list[str]] = {
    "shock_hero": ["indian_rupee_cash.jpg", "credit_card_debt.jpg", "scam_red_alert.jpg"],
    "split_bars": ["stock_sip_wealth.jpg", "salary_paycheck.jpg", "indian_rupee_cash.jpg"],
    "stamp_alert": ["scam_red_alert.jpg", "tax_govt_rbi.jpg", "credit_card_debt.jpg"],
    "comparison_cards": ["middle_class_family.jpg", "emi_home_rent.jpg", "stock_sip_wealth.jpg"],
    "checklist_cta": ["money_psychology_books.jpg", "middle_class_family.jpg", "tax_govt_rbi.jpg"],
}


def _score_text_for_visual(text_lower: str, keywords: tuple[str, ...]) -> int:
    score = 0
    for kw in keywords:
        if kw in text_lower:
            # Multi-word / Hindi phrase matches carry higher specificity weight
            score += 3 if (" " in kw or ord(kw[0]) > 127) else 2
    return score


def _load_stock_catalog() -> list[tuple[str, tuple[str, ...]]]:
    """Turn assets/scene_images/CATALOG.json into extra (filename, keywords) rows.

    Each fetched topic contributes its own words plus the plain-language aliases the matcher already
    understands, so a stock photo of "house keys" can answer an EMI scene without new plumbing.
    """
    path = SCENE_IMAGES_DIR / "CATALOG.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows: list[tuple[str, tuple[str, ...]]] = []
    for topic, entry in data.items():
        words: list[str] = [topic.replace("_", " ")]
        words += [w for w in str(entry.get("query", "")).split() if len(w) > 3]
        for fname in entry.get("files", []) or []:
            if (SCENE_IMAGES_DIR / fname).exists():
                rows.append((fname, tuple(dict.fromkeys(words))))
    return rows


if os.environ.get("DEEP_EXPLAINS_STOCK_CATALOG", "1") != "0":
    _STOCK_ROWS = _load_stock_catalog()
    if _STOCK_ROWS:
        VISUAL_CATALOG = list(VISUAL_CATALOG) + _STOCK_ROWS

def select_scene_image_paths(episode: dict[str, Any], scenes: list[dict[str, Any]]) -> list[Path]:
    """Return one exact matched editorial image Path for EVERY scene in `scenes`."""
    ep_title = str(episode.get("title", ""))
    ep_id = str(episode.get("episode_id", ""))
    ep_dir = ROOT_DIR / "episodes" / ep_id

    chosen: list[Path] = []
    prev_name: str | None = None
    used_counts: dict[str, int] = {}

    for idx, scene in enumerate(scenes):
        # 1. Explicit scene-specified image file (episode-relative or repo-relative)
        explicit = str(scene.get("image", "")).strip()
        if explicit:
            for cand in (Path(explicit), ep_dir / explicit, ROOT_DIR / explicit, SCENE_IMAGES_DIR / explicit):
                if cand.exists() and cand.is_file():
                    chosen.append(cand)
                    prev_name = cand.name
                    break
            else:
                explicit = ""
        if explicit:
            continue

        # 2. Check for episode-specific custom scene image (`episodes/<id>/images/<scene_id>.jpg|png`)
        sid = str(scene.get("id", f"scene_{idx}"))
        custom_found = None
        for ext in (".jpg", ".jpeg", ".png"):
            p = ep_dir / "images" / f"{sid}{ext}"
            if p.exists():
                custom_found = p
                break
        if custom_found:
            chosen.append(custom_found)
            prev_name = custom_found.name
            continue

        # 3. Audio-to-Image semantic scoring on THIS scene's spoken narration + headline + badge
        scene_text = " ".join(
            [
                str(scene.get("narration", "")),
                str(scene.get("headline", "")),
                str(scene.get("subtext", "")),
                str(scene.get("badge", "")),
                str(scene.get("stamp", "")),
                str(scene.get("caption", "")),
            ]
        ).lower()
        ep_context = f"{ep_title} {ep_id}".lower()
        layout = str(scene.get("layout", "shock_hero"))

        ranked: list[tuple[float, str]] = []
        for fname, kws in VISUAL_CATALOG:
            if not (SCENE_IMAGES_DIR / fname).exists():
                continue
            s_score = _score_text_for_visual(scene_text, kws) * 2.0
            e_score = _score_text_for_visual(ep_context, kws) * 0.5
            # Slight layout affinity bonus
            fallbacks = LAYOUT_FALLBACK_ORDER.get(layout, [])
            l_bonus = 1.2 if (fallbacks and fallbacks[0] == fname) else (0.5 if fname in fallbacks else 0.0)
            # Strong variety penalty so every scene cuts to a fresh, non-repeating visual!
            repeat_penalty = (-16.0 if fname == prev_name else 0.0) - (11.0 * used_counts.get(fname, 0))
            total = s_score + e_score + l_bonus + repeat_penalty
            ranked.append((total, fname))

        ranked.sort(key=lambda x: x[0], reverse=True)
        # Prefer an unused scene image whenever available so every beat has a fresh visual!
        unused_ranked = [r for r in ranked if used_counts.get(r[1], 0) == 0]
        if unused_ranked:
            best_name = unused_ranked[0][1]
        elif ranked:
            best_name = ranked[0][1]
        else:
            best_name = "indian_rupee_cash.jpg"

        best_path = SCENE_IMAGES_DIR / best_name
        chosen.append(best_path)
        prev_name = best_name
        used_counts[best_name] = used_counts.get(best_name, 0) + 1

    return chosen


def select_thumbnail_image_path(episode: dict[str, Any]) -> Path | None:
    """Choose the highest-impact hero photograph for this episode's 1280x720 YouTube thumbnail."""
    ep_id = str(episode.get("episode_id", ""))
    ep_dir = ROOT_DIR / "episodes" / ep_id
    for custom in ("thumbnail_hero.jpg", "thumbnail_hero.png", "hero.jpg", "hero.png"):
        p = ep_dir / custom
        if p.exists():
            return p

    thumb_ctx = " ".join(
        [
            str(episode.get("title", "")),
            ep_id,
            str(episode.get("thumbnail", {}).get("headline", "")),
            str(episode.get("thumbnail", {}).get("subheadline", "")),
            str(episode.get("thumbnail", {}).get("badge", "")),
        ]
    ).lower()

    best_score = -1
    best_path: Path | None = None
    for fname, kws in VISUAL_CATALOG:
        p = SCENE_IMAGES_DIR / fname
        if not p.exists():
            continue
        sc = _score_text_for_visual(thumb_ctx, kws)
        if sc > best_score:
            best_score = sc
            best_path = p

    if best_path is None:
        fallback = SCENE_IMAGES_DIR / "indian_rupee_cash.jpg"
        return fallback if fallback.exists() else None
    return best_path


@lru_cache(maxsize=32)
def image_file_to_data_uri(image_path_str: str) -> str:
    """Read an image file once and return a cached SVG-embeddable data URI."""
    p = Path(image_path_str)
    if not p.exists():
        return ""
    ext = p.suffix.lower()
    mime = "image/png" if ext == ".png" else "image/jpeg"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"
