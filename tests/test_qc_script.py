"""Tests for Hindi script, pronunciation, hook, duration & disclaimer QC."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from deep_explains.qc_script import evaluate_episode, evaluate_raw_script, normalize_text_for_tts

ROOT = Path(__file__).resolve().parent.parent


class TestHindiScriptQC(unittest.TestCase):
    def test_revamped_short_passes_qc(self) -> None:
        ep = json.loads(
            (ROOT / "episodes" / "2026-11-short-01-credit-card-trap" / "episode.json").read_text(
                encoding="utf-8"
            )
        )
        report = evaluate_episode(ep)
        self.assertTrue(report.passed, f"Expected pass, got findings: {report.findings}")
        self.assertGreaterEqual(report.score, 90)

    def test_revamped_long_passes_qc(self) -> None:
        ep = json.loads(
            (ROOT / "episodes" / "2026-12-long-01-indian-middle-class-trap" / "episode.json").read_text(
                encoding="utf-8"
            )
        )
        report = evaluate_episode(ep)
        self.assertTrue(report.passed, f"Expected pass, got findings: {report.findings}")
        self.assertGreaterEqual(report.score, 90)

    def test_catches_real_ep4_and_ep8_bugs(self) -> None:
        report = evaluate_raw_script(
            title="'गारंटीड 4% महीना' सच या धोखा? | Richest Man in Babylon Hindi (Niyam 4)",
            narration=(
                "स्वागत है दोस्तों। यह भविष्यवाणी नहीं बस एक उदाहरण है और किसी स्कीम का नाम मैं नहीं दूंगा। "
                "अगला दृश्य। अगले वीडियो में अर्काड और दबासीर की कहानी।"
            ),
            fmt="long",
            duration_seconds=220,
        )
        self.assertFalse(report.passed)
        codes = {f.code for f in report.findings}
        self.assertIn("SERIES_TITLE_KILLER", codes)
        self.assertIn("DEAD_ZONE_DURATION", codes)
        self.assertIn("LEAKED_STAGE_DIRECTION", codes)
        self.assertIn("TTS_PRONUNCIATION_TRAP", codes)
        self.assertIn("WEAK_HOOK_OPENING", codes)
        self.assertIn("DISCLAIMER_BLOAT_IN_SCRIPT", codes)

    def test_pronunciation_normalizer_fixes_traps(self) -> None:
        text = "अर्काड ने दबासीर को RBI और EMI का नियम समझाया।"
        norm, fixes = normalize_text_for_tts(text)
        self.assertIn("अर-काड", norm)
        self.assertIn("द-बा-सीर", norm)
        self.assertIn("आर-बी-आई", norm)
        self.assertIn("ई-एम-आई", norm)
        self.assertGreaterEqual(len(fixes), 4)


if __name__ == "__main__":
    unittest.main()
