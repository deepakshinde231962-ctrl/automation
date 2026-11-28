"""Unit tests for Copyright & YPP Originality Shield, Daily Content Factory & 'post kro' parser."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deep_explains.copyright_guard import evaluate_copyright_and_ypp
from deep_explains.daily_factory import (
    TOPIC_BANK_PATH,
    build_episode_from_topic_spec,
    extract_episode_id_from_issue_body,
    parse_post_command,
    prepare_daily_episode,
)
from deep_explains.qc_script import evaluate_episode
from deep_explains.security import ROOT_DIR


class TestCopyrightAndDailyFactory(unittest.TestCase):
    def test_all_existing_episodes_pass_copyright_and_ypp_shield(self) -> None:
        episodes = sorted((ROOT_DIR / "episodes").glob("*/episode.json"))
        self.assertGreaterEqual(len(episodes), 5)
        for ep_json in episodes:
            ep = json.loads(ep_json.read_text(encoding="utf-8"))
            rep = evaluate_copyright_and_ypp(ep)
            self.assertTrue(rep.copyright_safe, f"{ep['episode_id']} failed copyright: {rep.to_dict()}")
            self.assertTrue(rep.ypp_safe, f"{ep['episode_id']} failed YPP: {rep.to_dict()}")
            self.assertGreaterEqual(rep.score, 92, f"{ep['episode_id']} low score: {rep.to_dict()}")

    def test_entire_daily_topic_bank_compiles_to_100_qc_and_copyright_safe(self) -> None:
        bank = json.loads(TOPIC_BANK_PATH.read_text(encoding="utf-8"))
        topics = bank["topics"]
        self.assertGreaterEqual(len(topics), 20)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_eps = Path(tmp) / "episodes"
            tmp_eps.mkdir()
            # Copy existing 5 episodes into tmp_eps so similarity checks cover ALL 25 episodes together
            for existing in (ROOT_DIR / "episodes").glob("*/episode.json"):
                dst = tmp_eps / existing.parent.name
                dst.mkdir()
                (dst / "episode.json").write_text(existing.read_text(encoding="utf-8"), encoding="utf-8")

            for spec in topics:
                ep = build_episode_from_topic_spec(spec)
                ep_dir = tmp_eps / ep["episode_id"]
                ep_dir.mkdir(exist_ok=True)
                (ep_dir / "episode.json").write_text(json.dumps(ep, ensure_ascii=False), encoding="utf-8")

                qc = evaluate_episode(ep)
                self.assertTrue(qc.passed, f"Topic {ep['episode_id']} failed QC: {qc.to_dict()}")
                self.assertGreaterEqual(qc.score, 92, f"Topic {ep['episode_id']} QC score {qc.score}: {qc.to_dict()}")

                cg = evaluate_copyright_and_ypp(ep, episodes_dir=tmp_eps)
                self.assertTrue(cg.copyright_safe, f"Topic {ep['episode_id']} failed copyright: {cg.to_dict()}")
                self.assertTrue(cg.ypp_safe, f"Topic {ep['episode_id']} failed YPP: {cg.to_dict()}")

    def test_copyright_guard_blocks_external_music_and_copyrighted_terms(self) -> None:
        bad_ep = {
            "episode_id": "bad-copy-test",
            "title": "Bollywood Song + Movie Clip Test",
            "description": "Watch https://youtube.com/watch?v=12345 right now",
            "external_music": "https://spotify.com/track/xyz",
            "scenes": [
                {
                    "id": "s1",
                    "start": 0.0,
                    "end": 10.0,
                    "narration": "यह छोटा टेस्ट है।",
                }
            ],
        }
        rep = evaluate_copyright_and_ypp(bad_ep)
        self.assertFalse(rep.copyright_safe)
        self.assertFalse(rep.ypp_safe)
        codes = {f.code for f in rep.findings}
        self.assertIn("EXTERNAL_MEDIA_URL", codes)
        self.assertIn("UNVERIFIED_EXTERNAL_ASSET", codes)
        self.assertIn("MISSING_DESCRIPTION_DISCLAIMER", codes)

    def test_post_kro_comment_parser_handles_hinglish_and_ignores_chatter(self) -> None:
        self.assertEqual(parse_post_command("post kro"), {"action": "publish", "privacy": "public"})
        self.assertEqual(parse_post_command("Post Karo!"), {"action": "publish", "privacy": "public"})
        self.assertEqual(parse_post_command("post kro public"), {"action": "publish", "privacy": "public"})
        self.assertEqual(parse_post_command("post private"), {"action": "publish", "privacy": "private"})
        self.assertEqual(parse_post_command("post kro unlisted"), {"action": "publish", "privacy": "unlisted"})
        self.assertEqual(parse_post_command("skip"), {"action": "skip", "privacy": None})
        self.assertEqual(parse_post_command("mat post karo"), {"action": "skip", "privacy": None})
        # Random comments MUST NEVER trigger publishing!
        self.assertEqual(parse_post_command("looks nice, will check tonight"), {"action": "ignore", "privacy": None})
        self.assertEqual(parse_post_command("video title change krdo"), {"action": "ignore", "privacy": None})

        body = "<!-- deep-explains-episode: 2026-12-short-04-fd-inflation-truth -->\n## Ready"
        self.assertEqual(extract_episode_id_from_issue_body(body), "2026-12-short-04-fd-inflation-truth")

    def test_daily_prepare_generates_and_builds_review_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ep_dir = root / "episodes"
            app_dir = root / "approvals"
            ep_dir.mkdir()
            app_dir.mkdir()

            res = prepare_daily_episode(
                preferred_format="short",
                tts_provider="dry-run",
                render_mp4=False,
                episodes_dir=ep_dir,
                approvals_dir=app_dir,
                topic_bank_path=TOPIC_BANK_PATH,
                artifact_name="episode-test-123",
                run_url="https://github.com/example/repo/actions/runs/123",
            )
            self.assertTrue(res["newly_generated"])
            self.assertTrue(res["copyright_safe"])
            self.assertTrue(res["ypp_safe"])
            md = Path(res["review_issue_md"]).read_text(encoding="utf-8")
            self.assertIn("post kro", md)
            self.assertIn(f"<!-- deep-explains-episode: {res['episode_id']} -->", md)

    def test_all_github_workflows_have_valid_yaml_structure(self) -> None:
        wf_dir = ROOT_DIR / ".github" / "workflows"
        workflows = sorted(wf_dir.glob("*.yml"))
        self.assertGreaterEqual(len(workflows), 6)
        for wf in workflows:
            text = wf.read_text(encoding="utf-8")
            self.assertNotIn("\t", text, f"{wf.name} must not contain tabs")
            lines = text.splitlines()
            in_block = False
            block_indent = 0
            for lineno, line in enumerate(lines, 1):
                stripped = line.lstrip(" ")
                indent = len(line) - len(stripped)
                if in_block:
                    if not stripped:
                        continue
                    if indent < block_indent:
                        self.assertFalse(
                            stripped.startswith(("- **", "**", "> ")),
                            f"{wf.name}:{lineno} has unindented content inside run: | block: {line!r}",
                        )
                        in_block = False
                if not in_block and stripped == "run: |":
                    in_block = True
                    block_indent = indent + 2
            try:
                import yaml  # type: ignore

                parsed = yaml.safe_load(text)
                self.assertIsInstance(parsed, dict, f"{wf.name} did not parse as YAML mapping")
                self.assertIn("jobs", parsed, f"{wf.name} missing jobs key")
            except ImportError:
                pass


if __name__ == "__main__":
    unittest.main()
