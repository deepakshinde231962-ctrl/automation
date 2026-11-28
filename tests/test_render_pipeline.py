"""Tests for procedural audio design, SVG frame generation, Indian formatting & scene retiming."""

from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path

from deep_explains.audio_design import generate_soundtrack_wav
from deep_explains.qc_script import evaluate_episode
from deep_explains.svg_video_renderer import (
    _format_inr,
    render_frame_svg,
    retime_scenes_to_duration,
)

ROOT = Path(__file__).resolve().parent.parent


class TestRenderPipeline(unittest.TestCase):
    def test_all_week1_episodes_pass_qc_100(self) -> None:
        ep_files = sorted((ROOT / "episodes").glob("*/episode.json"))
        self.assertGreaterEqual(len(ep_files), 5)
        for ep_file in ep_files:
            ep = json.loads(ep_file.read_text(encoding="utf-8"))
            qc = evaluate_episode(ep)
            self.assertTrue(qc.passed, f"{ep_file.parent.name} failed QC: {qc.findings}")
            self.assertGreaterEqual(qc.score, 90, f"{ep_file.parent.name} score too low: {qc.score}")

    def test_indian_rupee_formatting(self) -> None:
        self.assertEqual(_format_inr(900), "₹900")
        self.assertEqual(_format_inr(60000), "₹60,000")
        self.assertEqual(_format_inr(4331000), "₹43,31,000")
        self.assertEqual(_format_inr(10000000), "₹1,00,00,000")

    def test_retime_scenes_preserves_order_and_target_end(self) -> None:
        scenes = [
            {"id": "a", "start": 0.0, "end": 10.0},
            {"id": "b", "start": 10.0, "end": 40.0},
        ]
        retimed = retime_scenes_to_duration(scenes, 52.0)
        self.assertEqual(retimed[0]["start"], 0.0)
        self.assertAlmostEqual(retimed[0]["end"], 13.0, places=2)
        self.assertAlmostEqual(retimed[-1]["end"], 52.0, places=2)

    def test_render_frame_svg_for_all_layouts(self) -> None:
        ep = json.loads(
            (ROOT / "episodes" / "2026-11-short-01-credit-card-trap" / "episode.json").read_text(
                encoding="utf-8"
            )
        )
        scenes = ep["scenes"]
        for t in (1.0, 10.0, 20.0, 31.0, 42.0):
            svg = render_frame_svg(ep, scenes, t=t, total_duration=48.0, width=1080, height=1920)
            self.assertIn("<svg", svg)
            self.assertIn("DEEP EXPLAINS", svg)
            self.assertIn("Hind", svg)

    def test_procedural_soundtrack_wav(self) -> None:
        ep = json.loads(
            (ROOT / "episodes" / "2026-11-short-01-credit-card-trap" / "episode.json").read_text(
                encoding="utf-8"
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "bed.wav"
            generate_soundtrack_wav(ep, wav_path, total_duration=3.0)
            self.assertTrue(wav_path.exists())
            with wave.open(str(wav_path), "rb") as wf:
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getframerate(), 44100)
                self.assertGreater(wf.getnframes(), 100000)


if __name__ == "__main__":
    unittest.main()
