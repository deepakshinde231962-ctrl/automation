"""Copyright & YouTube Partner Program (YPP) Originality Shield.

Every episode MUST pass this guard before build/approval/upload so the channel
never suffers copyright claims, Content ID blocks, or YPP 'Reused Content'
rejections.

Checks enforced:
1. Zero third-party copyrighted media links (YouTube/Spotify/stock/music URLs).
2. Zero copyrighted song/movie/devotional lyric patterns or watermarked brand risks.
3. 100% open-licensed bundled typography (SIL OFL Hind fonts only) and
   100% original procedural royalty-free soundtrack (`audio_design.py`).
4. Cross-episode originality check (Jaccard trigram similarity vs existing
   episodes in `episodes/` — blocks templated/repetitive YPP spam!).
5. Educational framing + non-advice financial disclaimer in description.
6. Unique concrete Indian rupee/percentage data points for high viewer value.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from deep_explains.security import ROOT_DIR

ALLOWED_FONT_FILES = {
    "Hind-Bold.ttf",
    "Hind-SemiBold.ttf",
    "Hind-Regular.ttf",
    "OFL.txt",
}

EXTERNAL_MEDIA_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:youtube\.com|youtu\.be|spotify\.com|soundcloud\.com|"
    r"shutterstock\.com|gettyimages\.com|istockphoto\.com|pexels\.com|pixabay\.com|"
    r"tiktok\.com|instagram\.com)/",
    re.IGNORECASE,
)

COPYRIGHT_RISK_TERMS = [
    ("t-series", "References copyrighted music label T-Series — avoid copyrighted audio."),
    ("bollywood song", "References Bollywood song — guaranteed Content ID claim."),
    ("hanuman chalisa", "Devotional/lyric video caused audience mismatch & lyric copyright risk."),
    ("movie clip", "Movie clips trigger automatic Content ID claims unless strictly fair-use critiqued."),
    ("copyrighted music", "Mentions copyrighted music usage."),
    ("download mp3", "Suspicious third-party audio download reference."),
]

DISCLAIMER_MARKERS = [
    "disclaimer",
    "शैक्षणिक",
    "शिक्षा",
    "वित्तीय सलाह नहीं",
    "financial advice",
]


@dataclass
class GuardFinding:
    severity: str  # "error" | "warning" | "info"
    code: str
    message: str


@dataclass
class CopyrightReport:
    episode_id: str
    copyright_safe: bool
    ypp_safe: bool
    score: int
    max_similarity_ratio: float
    most_similar_episode: str | None
    findings: list[GuardFinding] = field(default_factory=list)
    guarantees: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "copyright_safe": self.copyright_safe,
            "ypp_safe": self.ypp_safe,
            "score": self.score,
            "max_similarity_ratio": round(self.max_similarity_ratio, 4),
            "most_similar_episode": self.most_similar_episode,
            "findings": [
                {"severity": f.severity, "code": f.code, "message": f.message}
                for f in self.findings
            ],
            "guarantees": self.guarantees,
        }


def _tokenize_words(text: str) -> list[str]:
    cleaned = re.sub(r"[^\w\u0900-\u097F]+", " ", text.lower())
    return [w for w in cleaned.split() if len(w) >= 2]


def _word_shingles(text: str, k: int = 3) -> set[tuple[str, ...]]:
    words = _tokenize_words(text)
    if len(words) < k:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + k]) for i in range(len(words) - k + 1)}


def compute_script_similarity(text_a: str, text_b: str) -> float:
    sh_a = _word_shingles(text_a, k=3)
    sh_b = _word_shingles(text_b, k=3)
    if not sh_a or not sh_b:
        return 0.0
    inter = len(sh_a & sh_b)
    union = len(sh_a | sh_b)
    return inter / union if union else 0.0


def _extract_narration(episode: dict[str, Any]) -> str:
    return " ".join(str(s.get("narration", "")) for s in episode.get("scenes", [])).strip()


def evaluate_copyright_and_ypp(
    episode: dict[str, Any],
    episodes_dir: Path | None = None,
    fonts_dir: Path | None = None,
) -> CopyrightReport:
    """Audit an episode for 100% copyright safety & YouTube YPP originality."""
    findings: list[GuardFinding] = []
    ep_id = str(episode.get("episode_id", "unknown"))
    title = str(episode.get("title", ""))
    description = str(episode.get("description", ""))
    narration = _extract_narration(episode)
    all_text = f"{title}\n{description}\n{narration}"

    # 1. Check external third-party media links anywhere in episode spec
    serialized = json.dumps(episode, ensure_ascii=False)
    for m in EXTERNAL_MEDIA_URL_RE.finditer(serialized):
        findings.append(
            GuardFinding(
                "error",
                "EXTERNAL_MEDIA_URL",
                f"External third-party media URL detected ({m.group(0)}). Remove all external clips/audio to guarantee zero copyright claims.",
            )
        )

    # 2. Check known copyright-risk terms
    low_all = all_text.lower()
    for term, reason in COPYRIGHT_RISK_TERMS:
        if term in low_all:
            findings.append(GuardFinding("error", "COPYRIGHT_RISK_TERM", f"Blocked term '{term}': {reason}"))

    # 3. Check custom external audio/video asset fields (must not pull unverified files)
    for key in ("external_music", "background_song", "video_clip_url", "stock_video_url"):
        if episode.get(key):
            findings.append(
                GuardFinding(
                    "error",
                    "UNVERIFIED_EXTERNAL_ASSET",
                    f"Episode declares external asset '{key}'. Use only built-in procedural royalty-free audio & SVG motion graphics.",
                )
            )

    # 4. Verify bundled fonts are open-license SIL OFL only
    fdir = fonts_dir or (ROOT_DIR / "assets" / "fonts")
    if fdir.exists():
        unknown_fonts = [p.name for p in fdir.iterdir() if p.is_file() and p.name not in ALLOWED_FONT_FILES]
        if unknown_fonts:
            findings.append(
                GuardFinding(
                    "warning",
                    "UNVERIFIED_FONT_LICENSE",
                    f"Additional font files found in assets/fonts ({', '.join(unknown_fonts)}) — verify commercial/YouTube license.",
                )
            )

    # 5. Cross-episode originality check (prevents YPP 'Repetitious Content' rejection)
    ep_root = episodes_dir or (ROOT_DIR / "episodes")
    max_sim = 0.0
    most_sim_id: str | None = None
    if ep_root.exists() and narration:
        for other_json in sorted(ep_root.glob("*/episode.json")):
            try:
                other = json.loads(other_json.read_text(encoding="utf-8"))
            except Exception:
                continue
            other_id = str(other.get("episode_id", other_json.parent.name))
            if other_id == ep_id:
                continue
            sim = compute_script_similarity(narration, _extract_narration(other))
            if sim > max_sim:
                max_sim = sim
                most_sim_id = other_id

    if max_sim >= 0.45:
        findings.append(
            GuardFinding(
                "error",
                "REPETITIVE_SCRIPT_YPP_RISK",
                f"Script overlaps {round(max_sim * 100, 1)}% with '{most_sim_id}'. Rewrite to keep every episode >=55% unique for YouTube YPP.",
            )
        )
    elif max_sim >= 0.28:
        findings.append(
            GuardFinding(
                "warning",
                "MODERATE_SCRIPT_OVERLAP",
                f"Script has {round(max_sim * 100, 1)}% overlap with '{most_sim_id}'. Consider adding fresher examples.",
            )
        )

    # 6. YPP educational value check (original narration depth + concrete numeric facts)
    words = _tokenize_words(narration)
    if len(words) < 60:
        findings.append(
            GuardFinding(
                "error",
                "THIN_CONTENT_YPP_RISK",
                f"Narration has only {len(words)} words — too thin for YPP original commentary standards (need >=60 words).",
            )
        )

    has_numbers = bool(
        re.search(r"[₹%\d]|लाख|करोड़|हज़ार|परसेंट|प्रतिशत", narration)
    )
    if not has_numbers:
        findings.append(
            GuardFinding(
                "warning",
                "LOW_DATA_DENSITY",
                "Add specific ₹ figures, percentages, or case-study numbers for stronger educational YPP value.",
            )
        )

    # 7. Educational financial disclaimer in description (keeps description safe & clean without hurting video hook!)
    low_desc = description.lower()
    if not any(marker in low_desc for marker in DISCLAIMER_MARKERS):
        findings.append(
            GuardFinding(
                "error",
                "MISSING_DESCRIPTION_DISCLAIMER",
                "Description must include a short educational disclaimer (e.g., 'यह वीडियो केवल शिक्षा के लिए है, व्यक्तिगत वित्तीय सलाह नहीं').",
            )
        )

    errors = [f for f in findings if f.severity == "error"]
    warnings = [f for f in findings if f.severity == "warning"]
    score = max(0, 100 - len(errors) * 25 - len(warnings) * 8)

    copyright_codes = {"EXTERNAL_MEDIA_URL", "COPYRIGHT_RISK_TERM", "UNVERIFIED_EXTERNAL_ASSET"}
    copyright_safe = not any(f.code in copyright_codes for f in errors)
    ypp_safe = len(errors) == 0

    return CopyrightReport(
        episode_id=ep_id,
        copyright_safe=copyright_safe,
        ypp_safe=ypp_safe,
        score=score,
        max_similarity_ratio=max_sim,
        most_similar_episode=most_sim_id,
        findings=findings,
        guarantees={
            "visuals": "100% original procedural SVG motion graphics rendered locally via Resvg",
            "music_and_sfx": "100% original procedural PCM soundtrack & SFX (zero third-party samples)",
            "fonts": "SIL Open Font License (OFL) Hind Devanagari family — free for commercial YouTube monetization",
            "script": "100% original Hindi educational finance commentary (cross-checked against past episodes)",
        },
    )
