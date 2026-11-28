"""Tests for HyperFrames HTML storyboard, SVG thumbnail, SRT/VTT captions & metadata build."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from deep_explains.storyboard_engine import build_episode_package

ROOT = Path(__file__).resolve().parent.parent


class TestStoryboardAndBuild(unittest.TestCase):
    def test_build_short_episode_package(self) -> None:
        ep_dir = ROOT / "episodes" / "2026-11-short-01-credit-card-trap"
        with tempfile.TemporaryDirectory() as tmp:
            res = build_episode_package(ep_dir, output_root=Path(tmp))
            self.assertEqual(res["episode_id"], "2026-11-short-01-credit-card-trap")
            self.assertTrue(res["qc"]["passed"])

            out_dir = Path(res["build_dir"])
            player_html = (out_dir / "player.html").read_text(encoding="utf-8")
            thumb_svg = (out_dir / "thumbnail.svg").read_text(encoding="utf-8")
            srt = (out_dir / "captions.srt").read_text(encoding="utf-8")
            vtt = (out_dir / "captions.vtt").read_text(encoding="utf-8")
            meta = json.loads((out_dir / "metadata.json").read_text(encoding="utf-8"))

            self.assertIn("window.__HYPERFRAMES_SEEK__", player_html)
            self.assertIn("₹60,000", player_html)
            self.assertIn("<svg", thumb_svg)
            self.assertIn("-->", srt)
            self.assertTrue(vtt.startswith("WEBVTT"))
            self.assertEqual(meta["aspect_ratio"], "9:16")
            self.assertGreaterEqual(len(meta["ab_title_variants"]), 2)


if __name__ == "__main__":
    unittest.main()
