"""Unit tests for Copyright & YPP Originality Shield, Daily Content Factory & 'post kro' parser."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deep_explains.copyright_guard import evaluate_copyright_and_ypp
from deep_explains.daily_factory import (
    TOPIC_BANK_PATH,
    select_or_generate_next_episode,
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

    def test_workflow_heredoc_terminators_align_with_block_base(self) -> None:
        """An indented heredoc terminator (`  PY`) never matches bash's expected
        delimiter at column 0 after YAML dedent — the whole rest of the script is
        swallowed as heredoc body and the step dies with 'unexpected EOF from if'.
        This silently broke the factory build step on 2026-12-28 (5 failed runs).
        Every heredoc terminator must sit exactly at its run-block's base indent.
        """
        wf_dir = ROOT_DIR / ".github" / "workflows"
        offenders: list[str] = []
        for wf in sorted(wf_dir.glob("*.yml")):
            lines = wf.read_text(encoding="utf-8").splitlines()
            i = 0
            while i < len(lines):
                if not re.search(r"\brun:\s*[|>]-\s*$|\brun:\s*[|>]\s*$", lines[i]):
                    i += 1
                    continue
                j = i + 1
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j >= len(lines):
                    break
                base = len(lines[j]) - len(lines[j].lstrip())
                k = j
                while k < len(lines) and (
                    not lines[k].strip()
                    or (len(lines[k]) - len(lines[k].lstrip())) >= base
                ):
                    m = re.search(r"<<-?\s*'?\"?([A-Za-z_][A-Za-z0-9_]*)'?\"?", lines[k])
                    if m and "<<" in lines[k]:
                        delim = m.group(1)
                        t = k + 1
                        while t < len(lines) and lines[t].strip() != delim:
                            t += 1
                        if t >= len(lines):
                            offenders.append(f"{wf.name}:{k + 1} heredoc '{delim}' has no terminator")
                        else:
                            tindent = len(lines[t]) - len(lines[t].lstrip())
                            if tindent != base:
                                offenders.append(
                                    f"{wf.name}:{t + 1} terminator '{delim}' indent {tindent} != block base {base}"
                                )
                    k += 1
                i = k
        self.assertEqual(offenders, [], "misaligned heredoc terminators:\n" + "\n".join(offenders))


if __name__ == "__main__":
    unittest.main()


class TestSelectionStaleMarkers(unittest.TestCase):
    """A review marker used to hide an episode forever, draining the selection pool.

    Every prepare writes `<episode>.review_ready.json` and nothing ever cleared it, so an episode that was
    rendered once but not published became unselectable. The factory marched alphabetically past the two
    genuine unpublished Long episodes on every Wed/Sun and picked already-live January episodes instead.
    """

    def _episode(self, root: Path, ep_id: str) -> None:
        d = root / ep_id
        d.mkdir(parents=True)
        (d / "episode.json").write_text(json.dumps(
            {"episode_id": ep_id, "format": "long", "title": ep_id}), encoding="utf-8")

    def _marker(self, approvals: Path, ep_id: str, when: str) -> None:
        approvals.mkdir(parents=True, exist_ok=True)
        (approvals / f"{ep_id}.review_ready.json").write_text(json.dumps(
            {"episode_id": ep_id, "prepared_at_utc": when}), encoding="utf-8")

    def test_stale_marker_no_longer_hides_the_episode(self) -> None:
        import datetime as _dt
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2026-12-long-07-first")
            self._episode(eps, "2027-01-long-08-second")
            stale = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=10)).isoformat()
            self._marker(apps, "2026-12-long-07-first", stale)
            picked, generated = select_or_generate_next_episode(
                preferred_format="long", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json")
            self.assertFalse(generated)
            self.assertEqual(picked.name, "2026-12-long-07-first")

    def test_fresh_marker_still_skips_for_the_rest_of_the_day(self) -> None:
        import datetime as _dt
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2026-12-long-07-first")
            self._episode(eps, "2027-01-long-08-second")
            fresh = _dt.datetime.now(_dt.timezone.utc).isoformat()
            self._marker(apps, "2026-12-long-07-first", fresh)
            picked, _generated = select_or_generate_next_episode(
                preferred_format="long", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json")
            self.assertEqual(picked.name, "2027-01-long-08-second")



class TestSelectionExcludeEpisodes(unittest.TestCase):
    """exclude_episodes hard-skips slugs in BOTH selection passes.

    Regression (2026-12-29): long-16 was destined for Dec-30 via a prepared
    release (no receipt yet) and advance-scheduling selected it AGAIN for
    Jan-03 - the same episode would have published twice. bulk_schedule now
    passes prepared-release episodes as exclusions.
    """

    def _episode(self, root: Path, ep_id: str) -> None:
        d = root / ep_id
        d.mkdir(parents=True)
        (d / "episode.json").write_text(json.dumps(
            {"episode_id": ep_id, "format": "long", "title": ep_id}), encoding="utf-8")

    def test_excluded_existing_dir_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2027-01-long-16-destined-elsewhere")
            self._episode(eps, "2027-01-long-17-next")
            picked, generated = select_or_generate_next_episode(
                preferred_format="long", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json",
                exclude_episodes={"2027-01-long-16-destined-elsewhere"})
            self.assertFalse(generated)
            self.assertEqual(picked.name, "2027-01-long-17-next")

    def test_excluded_bank_slug_is_skipped(self) -> None:
        bank = json.loads(TOPIC_BANK_PATH.read_text(encoding="utf-8"))
        first_long = next(t["slug"] for t in bank["topics"] if t.get("format") == "long")
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            picked, _generated = select_or_generate_next_episode(
                preferred_format="long", episodes_dir=eps, approvals_dir=apps,
                exclude_episodes={first_long})
            self.assertNotEqual(picked.name, first_long)


class TestLiveAwareSelectionRetiresGhosts(unittest.TestCase):
    """Receipt-only selection handed out already-live 'ghost' episodes for three days
    (24-26 Dec 2026): each publish slot burned retiring one ghost at the gate.
    When the caller can see the live channel, selection must retire ALL exact-title
    ghosts up front (receipts written) and pick a genuine episode in the same pass.
    Fuzzy-similar titles must NOT retire a genuine episode, and with no live list
    the old receipt-based behavior is unchanged.
    """

    def _episode(self, root: Path, ep_id: str, title: str, fmt: str = "short") -> None:
        d = root / ep_id
        d.mkdir(parents=True)
        (d / "episode.json").write_text(json.dumps(
            {"episode_id": ep_id, "format": fmt, "title": title}), encoding="utf-8")

    def test_live_ghost_dir_retired_and_genuine_picked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2027-01-short-01-ghost", "Ghost Video Title Real Math")
            self._episode(eps, "2027-01-short-02-genuine", "Totally Different Genuine Topic")
            live = [{"id": "VIDGHOST1", "title": "Ghost Video Title Real Math — Hindi",
                     "privacy": "public", "published_at": "2026-12-01T00:00:00Z"}]
            picked, generated = select_or_generate_next_episode(
                preferred_format="short", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json", live_videos=live)
            self.assertFalse(generated)
            self.assertEqual(picked.name, "2027-01-short-02-genuine")
            receipt = json.loads((apps / "2027-01-short-01-ghost.published.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["youtube_video_id"], "VIDGHOST1")
            self.assertEqual(receipt["source"], "live_reconcile_selection")

    def test_bank_topic_ghost_retired_without_materializing(self) -> None:
        bank = json.loads(TOPIC_BANK_PATH.read_text(encoding="utf-8"))
        specs = [t for t in bank["topics"] if t.get("format") == "short"][:2]
        self.assertEqual(len(specs), 2)
        ghost, genuine = dict(specs[0]), dict(specs[1])
        ghost["slug"] = "2099-01-short-01-ghost"
        genuine["slug"] = "2099-01-short-02-genuine"
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            bank_path = Path(tmp) / "bank.json"
            bank_path.write_text(json.dumps({"topics": [ghost, genuine]}), encoding="utf-8")
            live = [{"id": "VIDBANK1", "title": ghost["title"], "privacy": "public",
                     "published_at": "2026-12-02T00:00:00Z"}]
            picked, generated = select_or_generate_next_episode(
                preferred_format="short", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=bank_path, live_videos=live)
            self.assertTrue(generated)
            self.assertEqual(picked.name, "2099-01-short-02-genuine")
            self.assertTrue((apps / "2099-01-short-01-ghost.published.json").exists())
            self.assertFalse((eps / "2099-01-short-01-ghost").exists())

    def test_fuzzy_similar_title_does_not_retire_genuine(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2027-01-short-01-genuine", "Emergency Fund 6 Mahine Ka Buffer Plan")
            live = [{"id": "VIDOTHER1", "title": "Emergency Fund Kaise Banayein Step By Step Guide",
                     "privacy": "public", "published_at": "2026-12-01T00:00:00Z"}]
            picked, _generated = select_or_generate_next_episode(
                preferred_format="short", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json", live_videos=live)
            self.assertEqual(picked.name, "2027-01-short-01-genuine")
            self.assertFalse((apps / "2027-01-short-01-genuine.published.json").exists())

    def test_no_live_list_keeps_receipt_only_behavior(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            eps = Path(tmp) / "episodes"
            apps = Path(tmp) / "approvals"
            self._episode(eps, "2027-01-short-01-first", "First Episode Title")
            picked, _generated = select_or_generate_next_episode(
                preferred_format="short", episodes_dir=eps, approvals_dir=apps,
                topic_bank_path=Path(tmp) / "no-bank.json")
            self.assertEqual(picked.name, "2027-01-short-01-first")


class TestStringMetricsDoNotCrashThumbnail(unittest.TestCase):
    """A bank spec with shorthand string metrics ("FD 7%") crashed generate_thumbnail_svg with
    AttributeError and silently killed the 2026-12-27 Long prepare. Both the builder and the
    thumbnail renderer now normalize instead of trusting the shape."""

    def test_long15_bank_spec_builds_and_renders_thumbnail(self) -> None:
        from deep_explains.storyboard_engine import generate_thumbnail_svg

        bank = json.loads(TOPIC_BANK_PATH.read_text(encoding="utf-8"))
        spec = next(t for t in bank["topics"] if t["slug"] == "2027-01-long-15-fd-real-return-inflation-truth")
        ep = build_episode_from_topic_spec(spec)
        self.assertIsInstance(ep["thumbnail"]["metric_left"], dict)
        svg = generate_thumbnail_svg(ep)
        self.assertIn("<svg", svg)

    def test_thumbnail_accepts_string_metrics_directly(self) -> None:
        from deep_explains.storyboard_engine import generate_thumbnail_svg

        ep = {"title": "FD ka sach", "thumbnail": {
            "badge": "TEST", "headline": "FD = 0?", "subheadline": "sach",
            "metric_left": "7%", "metric_right": "₹0"}}
        svg = generate_thumbnail_svg(ep)
        self.assertIn("7%", svg)
        self.assertIn("₹0", svg)
