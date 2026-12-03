"""Automated Hindi Script, Hook, Pronunciation & Metadata Quality Gate.

Built directly to eliminate the real failure modes observed on @DeepExplainsOfficial:
1. Leaked stage directions spoken aloud (e.g., 'अगला दृश्य')
2. Hindi TTS mispronunciations (e.g., 'दबासीर' read as 'बवासीर')
3. Cold-CTR-killing series suffixes in titles ('Ep 5', 'Niyam 4', 'Part 2')
4. Dead-zone video lengths (horizontal 2-7 min videos)
5. Mid-script compliance/disclaimer bloat killing storytelling momentum
6. Weak hooks without concrete tension/numbers in the first 3 seconds
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_PRONUNCIATION_PATH = ROOT_DIR / "config" / "pronunciation_hi.json"

SERIES_TITLE_PATTERN = re.compile(
    r"(\(\s*(ep|episode|part|niyam|नियम|भाग)\s*\d+\s*\)|[-|–]\s*(ep|episode|part|niyam)\s*\d+\b)",
    re.IGNORECASE,
)

WEAK_OPENING_PATTERNS = [
    re.compile(r"^\s*(नमस्ते|नमस्कार|हैलो|हेलो|स्वागत है|वेलकम)", re.IGNORECASE),
    re.compile(r"आज के (इस )?वीडियो में (हम|मैं)", re.IGNORECASE),
]

NARRATION_DISCLAIMER_PATTERNS = [
    re.compile(r"भविष्यवाणी नहीं", re.IGNORECASE),
    re.compile(r"गारंटी नहीं", re.IGNORECASE),
    re.compile(r"बाजार दर नहीं", re.IGNORECASE),
    re.compile(r"असली रिकॉर्ड नहीं", re.IGNORECASE),
    re.compile(r"स्कीम का नाम (मैं )?नहीं", re.IGNORECASE),
    re.compile(r"व्यक्तिगत (वित्तीय|निवेश|कानूनी) सलाह नहीं", re.IGNORECASE),
    re.compile(r"किताब की पंक्तियां नहीं", re.IGNORECASE),
    re.compile(r"कोई कमाई का अनुमान", re.IGNORECASE),
]

HOOK_SIGNAL_PATTERN = re.compile(r"(₹|\d|%|\?|!|ट्रैप|गलती|धोखा|गायब|नुक़सान|नुकसान|बर्बाद|सच|TRAP|SCAM)", re.IGNORECASE)


@dataclass
class QCFinding:
    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    location: str = "episode"
    fix_hint: str = ""


@dataclass
class QCReport:
    episode_id: str
    passed: bool
    score: int
    total_duration_seconds: float
    word_count: int
    findings: list[QCFinding] = field(default_factory=list)
    pronunciation_fixes_applied: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "episode_id": self.episode_id,
            "passed": self.passed,
            "score": self.score,
            "total_duration_seconds": round(self.total_duration_seconds, 2),
            "word_count": self.word_count,
            "error_count": sum(1 for f in self.findings if f.severity == "error"),
            "warning_count": sum(1 for f in self.findings if f.severity == "warning"),
            "findings": [asdict(f) for f in self.findings],
            "pronunciation_fixes_applied": self.pronunciation_fixes_applied,
        }


def load_pronunciation_config(path: Path | None = None) -> dict[str, Any]:
    cfg_path = path or DEFAULT_PRONUNCIATION_PATH
    if not cfg_path.exists():
        return {
            "phonetic_replacements": {},
            "risky_mispronunciations": [],
            "forbidden_leaked_stage_directions": ["अगला दृश्य", "[SCENE", "[B-ROLL", "[SFX"],
        }
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def normalize_text_for_tts(
    text: str, config: dict[str, Any] | None = None
) -> tuple[str, list[dict[str, str]]]:
    """Apply Hindi phonetic replacements so TTS pronounces names & acronyms cleanly."""
    cfg = config or load_pronunciation_config()
    replacements: dict[str, str] = cfg.get("phonetic_replacements", {})
    normalized = text
    applied: list[dict[str, str]] = []

    for src, dst in replacements.items():
        if src in normalized:
            # For ASCII acronyms, match whole word boundaries so we don't break substrings
            if src.isascii() and src.isalpha():
                pattern = re.compile(rf"\b{re.escape(src)}\b")
                if pattern.search(normalized):
                    normalized = pattern.sub(dst, normalized)
                    applied.append({"from": src, "to": dst})
            else:
                normalized = normalized.replace(src, dst)
                applied.append({"from": src, "to": dst})

    return normalized, applied


def evaluate_episode(episode: dict[str, Any], config: dict[str, Any] | None = None) -> QCReport:
    """Run all automated Hindi script, hook, title, duration & pronunciation checks."""
    cfg = config or load_pronunciation_config()
    findings: list[QCFinding] = []
    score = 100

    episode_id = str(episode.get("episode_id", "untitled"))
    fmt = str(episode.get("format", "short")).lower()
    title = str(episode.get("title", "")).strip()
    description = str(episode.get("description", "")).strip()
    scenes: list[dict[str, Any]] = list(episode.get("scenes", []))

    # 1. Title checks
    if not title:
        findings.append(
            QCFinding("error", "MISSING_TITLE", "Episode title is empty.", "title", "Add a standalone curiosity title.")
        )
        score -= 25
    else:
        if SERIES_TITLE_PATTERN.search(title):
            findings.append(
                QCFinding(
                    "error",
                    "SERIES_TITLE_KILLER",
                    f"Title contains episode/part numbering ('{title}'), which suppresses cold-viewer CTR.",
                    "title",
                    "Make every video title standalone; group episodes using YouTube Playlists instead.",
                )
            )
            score -= 20
        if len(title) > 78:
            findings.append(
                QCFinding(
                    "warning",
                    "TITLE_TOO_LONG",
                    f"Title is {len(title)} chars; mobile YouTube truncates past ~65-72 chars.",
                    "title",
                    "Front-load the ₹ number or conflict in the first 50 characters.",
                )
            )
            score -= 6

    # 2. Duration checks
    total_duration = 0.0
    if scenes:
        total_duration = max(float(s.get("end", 0.0)) for s in scenes)
    elif "target_seconds" in episode:
        total_duration = float(episode["target_seconds"])

    # Tag hygiene: every upload needs 8-10 strong Hindi search tags (user standard)
    _tags = episode.get("tags") or []
    if len(_tags) < 8:
        findings.append(
            QCFinding(
                "warning",
                "THIN_TAGS",
                f"Only {len(_tags)} tags — target 8-10 Hindi finance tags for search discovery.",
                "tags",
                "Add niche + Hindi keyword tags before publishing.",
            )
        )
        score -= 4

    if fmt == "short":
        if total_duration > 58.0:
            findings.append(
                QCFinding(
                    "error",
                    "SHORT_TOO_LONG",
                    f"Short duration is {total_duration:.1f}s (ideal viral Shorts sweet spot: 40-56s).",
                    "duration",
                    "Tighten scenes so the Short finishes under 56 seconds with a tight loop.",
                )
            )
            score -= 18
        elif total_duration < 20.0:
            findings.append(
                QCFinding(
                    "warning",
                    "SHORT_TOO_SHORT",
                    f"Short duration is only {total_duration:.1f}s; aim for 40-55s for strong retention watch time.",
                    "duration",
                )
            )
            score -= 8
    else:
        if 120.0 <= total_duration < 600.0:
            findings.append(
                QCFinding(
                    "error",
                    "DEAD_ZONE_DURATION",
                    f"Long-form video is {total_duration/60:.1f} min — right inside YouTube's 2-10 min dead zone (watch-time & mid-roll ads need 10+ min).",
                    "duration",
                    "Either tighten to a 48s vertical Short OR expand into a complete 10-14 min standalone deep dive.",
                )
            )
            score -= 20

    # 3. Scene & narration analysis
    forbidden_directions: list[str] = cfg.get("forbidden_leaked_stage_directions", [])
    risky_words: list[dict[str, str]] = cfg.get("risky_mispronunciations", [])
    all_narration_parts: list[str] = []
    all_pronunciation_fixes: list[dict[str, str]] = []
    seen_fixes: set[tuple[str, str]] = set()

    if not scenes:
        findings.append(
            QCFinding("error", "NO_SCENES", "Episode has zero scenes.", "scenes", "Add structured scene beats.")
        )
        score -= 30

    for idx, scene in enumerate(scenes):
        sid = scene.get("id", f"scene_{idx+1}")
        narration = str(scene.get("narration", "")).strip()
        all_narration_parts.append(narration)

        if not narration:
            findings.append(
                QCFinding("warning", "EMPTY_NARRATION", f"Scene '{sid}' has no spoken narration.", f"scene:{sid}")
            )
            score -= 5
            continue

        # Check leaked stage directions
        for marker in forbidden_directions:
            if marker.lower() in narration.lower():
                findings.append(
                    QCFinding(
                        "error",
                        "LEAKED_STAGE_DIRECTION",
                        f"Scene '{sid}' narration contains stage cue '{marker}' — TTS will speak it aloud!",
                        f"scene:{sid}",
                        f"Remove '{marker}' from narration; keep visual cues in scene layout fields only.",
                    )
                )
                score -= 25

        # Check risky pronunciation words
        for risk in risky_words:
            word = risk.get("word", "")
            if word and word in narration:
                findings.append(
                    QCFinding(
                        "warning",
                        "TTS_PRONUNCIATION_TRAP",
                        f"Scene '{sid}' contains '{word}': {risk.get('risk', 'TTS mispronunciation risk')}",
                        f"scene:{sid}",
                        f"Auto-normalizer maps '{word}' → '{risk.get('replacement', word)}' before TTS.",
                    )
                )
                score -= 6

        _, applied = normalize_text_for_tts(narration, cfg)
        for item in applied:
            key = (item["from"], item["to"])
            if key not in seen_fixes:
                seen_fixes.add(key)
                all_pronunciation_fixes.append(item)

        # Shorts pacing check: each beat should not exceed 14s without visual shift
        if fmt == "short":
            dur = float(scene.get("end", 0.0)) - float(scene.get("start", 0.0))
            if dur > 14.0:
                findings.append(
                    QCFinding(
                        "warning",
                        "SLOW_SHORT_BEAT",
                        f"Scene '{sid}' runs {dur:.1f}s without a visual cut; Shorts perform best with visual changes every 4-11s.",
                        f"scene:{sid}",
                    )
                )
                score -= 5

    full_narration = " ".join(all_narration_parts).strip()
    word_count = len(full_narration.split()) if full_narration else 0

    # 4. Hook check (first scene)
    if scenes:
        first_narration = str(scenes[0].get("narration", "")).strip()
        for pat in WEAK_OPENING_PATTERNS:
            if pat.search(first_narration[:120]):
                findings.append(
                    QCFinding(
                        "error",
                        "WEAK_HOOK_OPENING",
                        "First 3 seconds open with a generic greeting/intro instead of conflict or curiosity.",
                        "scene:hook",
                        "Start immediately with a ₹ shock, myth bust, or painful real-world question.",
                    )
                )
                score -= 15
                break
        if first_narration and not HOOK_SIGNAL_PATTERN.search(first_narration[:180]):
            findings.append(
                QCFinding(
                    "warning",
                    "LOW_TENSION_HOOK",
                    "Opening hook lacks a concrete number, ₹ figure, or question mark.",
                    "scene:hook",
                    "Add a specific rupee figure or sharp contrast in line 1.",
                )
            )
            score -= 8

    # 5. Mid-script disclaimer bloat check
    disclaimer_hits = 0
    for pat in NARRATION_DISCLAIMER_PATTERNS:
        disclaimer_hits += len(pat.findall(full_narration))

    if disclaimer_hits >= 2:
        findings.append(
            QCFinding(
                "error",
                "DISCLAIMER_BLOAT_IN_SCRIPT",
                f"Found {disclaimer_hits} defensive disclaimer phrases inside spoken narration — this kills viewer retention.",
                "narration",
                "Move legal/educational disclaimers into the YouTube Description and a subtle bottom caption strip.",
            )
        )
        score -= 18
    elif disclaimer_hits == 1:
        findings.append(
            QCFinding(
                "info",
                "LIGHT_NARRATION_CAVEAT",
                "Found 1 caveat phrase in narration (acceptable, keep description for full disclaimer).",
                "narration",
            )
        )

    # 6. Description compliance check (finance profile)
    if "finance" in str(episode.get("profile", "")).lower():
        if "disclaimer" not in description.lower() and "शैक्षिक" not in description and "शिक्षा" not in description:
            findings.append(
                QCFinding(
                    "warning",
                    "MISSING_DESC_DISCLAIMER",
                    "Finance video description should include the clean educational disclaimer.",
                    "description",
                    "Add the standard 2-line Hindi educational disclaimer at the bottom of the description.",
                )
            )
            score -= 5

    score = max(0, min(100, score))
    has_errors = any(f.severity == "error" for f in findings)
    passed = (not has_errors) and score >= 70

    return QCReport(
        episode_id=episode_id,
        passed=passed,
        score=score,
        total_duration_seconds=total_duration,
        word_count=word_count,
        findings=findings,
        pronunciation_fixes_applied=all_pronunciation_fixes,
    )


def evaluate_raw_script(
    title: str,
    narration: str,
    fmt: str = "short",
    duration_seconds: float | None = None,
    description: str = "Disclaimer: यह वीडियो केवल शिक्षा के लिए है।",
) -> QCReport:
    """Convenience helper for QC-testing any raw Hindi script string (used in Studio QC Lab)."""
    words = len(narration.split())
    est_dur = duration_seconds if duration_seconds is not None else max(15.0, round(words / 2.35, 1))
    synthetic_episode = {
        "episode_id": "quick-qc-check",
        "profile": "deep-explains-finance",
        "format": fmt,
        "title": title,
        "description": description,
        "scenes": [
            {
                "id": "script_body",
                "start": 0.0,
                "end": est_dur,
                "narration": narration,
            }
        ],
    }
    return evaluate_episode(synthetic_episode)
