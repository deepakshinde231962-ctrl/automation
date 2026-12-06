"""Turn one flat narration line into delivery cues a TTS engine can actually act on.

A single `--rate +3%` for every scene is why the voice reads as a machine: real storytelling changes
speed and pitch *inside* a sentence. The patterns here are deliberately small and readable - each one
is a claim about how Hindi finance narration is actually spoken:

  * a question lifts at the end and slows slightly, so the listener gets a beat to think
  * a money figure is spoken a touch slower and lower - it is the thing being remembered
  * a contrast word (लेकिन, असल में, सच) gets a micro-pause before it
  * a list or a warning tightens and rises, because urgency is faster
  * the last sentence of a scene lands slower so the cut does not feel abrupt

The output is plain data (rate percents, pitch in Hz, pause seconds) so the same cues can be handed to
edge-tts, Chirp3, or OmniVoice without changing this module.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Delivery:
    """One speakable chunk with its delivery."""

    text: str
    rate_pct: int = 0      # edge-tts wants "+9%"; Chirp3 gets 1.0 + pct/100
    pitch_hz: int = 0      # negative = deeper
    pause_before: float = 0.0
    pause_after: float = 0.0
    reason: str = ""

    def edge_rate(self) -> str:
        return f"{self.rate_pct:+d}%"

    def edge_pitch(self) -> str:
        return f"{self.pitch_hz:+d}Hz"

    def chirp_rate(self) -> float:
        return round(1.0 + self.rate_pct / 100.0, 3)


QUESTION_END = re.compile(r"[?？]\s*$|[?？]")
MONEY = re.compile(r"(₹\s?[\d,.]+\s*(?:लाख|करोड़|हज़ार|Lakh|Crore|K|L)?|[\d,.]+\s*(?:लाख|करोड़|हज़ार|प्रतिशत|%)[^\s]*?)")
CONTRAST = ("लेकिन", "मगर", "असल में", "सच", "सच्चाई", "धोखा", "छुपा", "गलती")
URGENCY = ("तुरंत", "आज ही", "अभी", "ध्यान", "खतरा", "सावधान", "बचो", "रोको")
RESOLUTION = ("तो", "इसलिए", "इसका मतलब", "समाधान", "करें", "शुरू")

# How each cue moves the delivery. Small numbers on purpose: a +25% swing sounds like a different speaker.
CUE = {
    "question":   dict(rate=-4, pitch=+3, pause_before=0.10, pause_after=0.28),
    "money":      dict(rate=-3, pitch=-1, pause_before=0.06, pause_after=0.10),
    "contrast":   dict(rate=-2, pitch=+1, pause_before=0.22, pause_after=0.06),
    "urgency":    dict(rate=+6, pitch=+2, pause_before=0.08, pause_after=0.04),
    "resolution": dict(rate=-5, pitch=-1, pause_before=0.12, pause_after=0.10),
    "scene_end":  dict(rate=-6, pitch=-2, pause_before=0.0, pause_after=0.34),
}


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[।!?॥])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _has_any(text: str, words: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(w.lower() in low for w in words)


def cues_for(text: str, *, is_scene_end: bool = False) -> list[Delivery]:
    """Break one narration line into sentence-level deliveries with prosody attached."""
    sentences = _split_sentences(text)
    if not sentences:
        return []

    out: list[Delivery] = []
    for idx, sentence in enumerate(sentences):
        d = Delivery(text=sentence)
        reasons: list[str] = []

        if QUESTION_END.search(sentence):
            c = CUE["question"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_before += c["pause_before"]; d.pause_after += c["pause_after"]
            reasons.append("question")

        if MONEY.search(sentence):
            c = CUE["money"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_before += c["pause_before"]; d.pause_after += c["pause_after"]
            reasons.append("money")

        if _has_any(sentence, CONTRAST):
            c = CUE["contrast"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_before += c["pause_before"]
            reasons.append("contrast")

        if _has_any(sentence, URGENCY):
            c = CUE["urgency"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_after += c["pause_after"]
            reasons.append("urgency")

        if _has_any(sentence, RESOLUTION):
            c = CUE["resolution"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_before += c["pause_before"]
            reasons.append("resolution")

        if is_scene_end and idx == len(sentences) - 1:
            c = CUE["scene_end"]
            d.rate_pct += c["rate"]; d.pitch_hz += c["pitch"]
            d.pause_after += c["pause_after"]
            reasons.append("scene_end")

        # Never let the cues stack into a caricature.
        d.rate_pct = max(-14, min(12, d.rate_pct))
        d.pitch_hz = max(-8, min(8, d.pitch_hz))
        d.pause_before = round(min(0.45, d.pause_before), 3)
        d.pause_after = round(min(0.55, d.pause_after), 3)
        d.reason = "+".join(reasons) or "neutral"
        out.append(d)
    return out


def scene_delivery(narration: str, layout: str = "shock_hero") -> list[Delivery]:
    """Convenience wrapper: cues for a whole scene, with the scene's layout as a hint."""
    base = cues_for(narration, is_scene_end=True)
    if not base:
        return []
    # A warning layout should sit lower overall; a call-to-action lifts.
    if layout == "stamp_alert":
        for d in base:
            d.pitch_hz = max(-8, d.pitch_hz - 2)
    elif layout == "checklist_cta":
        for d in base:
            d.rate_pct = min(12, d.rate_pct + 3)
            d.pitch_hz = min(8, d.pitch_hz + 2)
    return base
