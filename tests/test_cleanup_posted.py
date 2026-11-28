"""Unit tests for 24-hour post-publish GitHub & local media auto-cleanup."""

from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deep_explains.cleanup_posted import (
    cleanup_posted_episodes,
    published_manifest_path,
    record_published_episode,
)


class TestCleanupPostedVideos(unittest.TestCase):
    def test_skips_before_24h_and_deletes_after_24h(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            approvals_dir = root / "approvals"
            output_dir = root / "output"
            episodes_dir = root / "episodes"

            ep_id = "2026-11-short-01-credit-card-trap"
            ep_out = output_dir / ep_id
            ep_out.mkdir(parents=True)
            mp4 = ep_out / f"{ep_id}.mp4"
            mp4.write_bytes(b"0" * 4096)
            wav = ep_out / "voiceover.mp3"
            wav.write_bytes(b"1" * 2048)

            ep_src = episodes_dir / ep_id
            ep_src.mkdir(parents=True)
            ep_json = ep_src / "episode.json"
            ep_json.write_text('{"episode_id": "2026-11-short-01-credit-card-trap"}\n', encoding="utf-8")
            stray_mp4 = ep_src / "draft.mp4"
            stray_mp4.write_bytes(b"2" * 1024)

            pub_time = dt.datetime(2026, 11, 28, 12, 0, 0, tzinfo=dt.timezone.utc)
            receipt_path = record_published_episode(
                episode_id=ep_id,
                video_id="abc123XYZ",
                privacy_status="public",
                retention_hours=24.0,
                published_at_utc=pub_time,
                approvals_dir=approvals_dir,
            )
            self.assertEqual(receipt_path, published_manifest_path(ep_id, approvals_dir))

            # 1) 23 hours later -> MUST NOT DELETE
            early_now = pub_time + dt.timedelta(hours=23)
            res_early = cleanup_posted_episodes(
                now_utc=early_now,
                approvals_dir=approvals_dir,
                output_dir=output_dir,
                episodes_dir=episodes_dir,
                github_token="",
            )
            self.assertEqual(len(res_early["cleaned_episodes"]), 0)
            self.assertEqual(len(res_early["skipped_episodes"]), 1)
            self.assertEqual(res_early["skipped_episodes"][0]["reason"], "retention_window_active")
            self.assertTrue(mp4.exists())
            self.assertTrue(stray_mp4.exists())

            # 2) 25 hours later, DRY-RUN -> previews freed bytes but deletes NOTHING
            due_now = pub_time + dt.timedelta(hours=25)
            res_dry = cleanup_posted_episodes(
                dry_run=True,
                now_utc=due_now,
                approvals_dir=approvals_dir,
                output_dir=output_dir,
                episodes_dir=episodes_dir,
                github_token="",
            )
            self.assertEqual(len(res_dry["cleaned_episodes"]), 1)
            self.assertFalse(res_dry["cleaned_episodes"][0]["marked_cleaned"])
            self.assertEqual(res_dry["total_bytes_freed"], 4096 + 2048 + 1024)
            self.assertTrue(mp4.exists())
            self.assertTrue(stray_mp4.exists())

            # 3) 25 hours later, LIVE -> deletes output/ & stray mp4, keeps episode.json, marks receipt cleaned
            res_live = cleanup_posted_episodes(
                dry_run=False,
                now_utc=due_now,
                approvals_dir=approvals_dir,
                output_dir=output_dir,
                episodes_dir=episodes_dir,
                github_token="",
            )
            self.assertEqual(len(res_live["cleaned_episodes"]), 1)
            self.assertTrue(res_live["cleaned_episodes"][0]["marked_cleaned"])
            self.assertEqual(res_live["total_bytes_freed"], 4096 + 2048 + 1024)
            self.assertFalse(ep_out.exists())
            self.assertFalse(stray_mp4.exists())
            self.assertTrue(ep_json.exists(), "Lightweight episode.json script history must be preserved")

            saved_receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertTrue(saved_receipt["cleaned_up"])
            self.assertIsNotNone(saved_receipt["cleaned_at_utc"])

            # 4) Re-running skips already cleaned episode
            res_again = cleanup_posted_episodes(
                now_utc=due_now + dt.timedelta(hours=6),
                approvals_dir=approvals_dir,
                output_dir=output_dir,
                episodes_dir=episodes_dir,
                github_token="",
            )
            self.assertEqual(len(res_again["cleaned_episodes"]), 0)
            self.assertEqual(res_again["skipped_episodes"][0]["reason"], "already_cleaned")

    def test_github_actions_artifact_and_release_asset_deletion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            approvals_dir = root / "approvals"
            output_dir = root / "output"
            episodes_dir = root / "episodes"

            ep_id = "2026-12-short-02-emi-vs-rent-shock"
            pub_time = dt.datetime(2026, 11, 28, 8, 0, 0, tzinfo=dt.timezone.utc)
            record_published_episode(
                episode_id=ep_id,
                video_id="yt987654",
                privacy_status="public",
                retention_hours=24.0,
                published_at_utc=pub_time,
                approvals_dir=approvals_dir,
            )

            calls: list[tuple[str, str]] = []

            def fake_github_api(method: str, url: str, _token: str) -> tuple[int, object]:
                calls.append((method, url))
                if method == "GET" and "/actions/artifacts" in url:
                    return 200, {
                        "artifacts": [
                            {
                                "id": 101,
                                "name": f"episode-{ep_id}-99911",
                                "size_in_bytes": 4_200_000,
                                "expired": False,
                            },
                            {
                                "id": 102,
                                "name": "episode-2026-12-short-03-4-percent-scam-math-99912",
                                "size_in_bytes": 3_900_000,
                                "expired": False,
                            },
                        ]
                    }
                if method == "GET" and "/releases" in url:
                    return 200, [
                        {
                            "tag_name": f"v-{ep_id}",
                            "name": f"Render {ep_id}",
                            "assets": [
                                {"id": 501, "name": f"{ep_id}.mp4", "size": 4_000_000},
                                {"id": 502, "name": "notes.txt", "size": 512},
                            ],
                        }
                    ]
                if method == "DELETE" and url.endswith("/actions/artifacts/101"):
                    return 204, {}
                if method == "DELETE" and url.endswith("/releases/assets/501"):
                    return 204, {}
                return 404, {"error": "unexpected"}

            res = cleanup_posted_episodes(
                now_utc=pub_time + dt.timedelta(hours=24, minutes=5),
                github_repo="deepakshinde231962-ctrl/automation",
                github_token="fake-test-token",
                approvals_dir=approvals_dir,
                output_dir=output_dir,
                episodes_dir=episodes_dir,
                request_fn=fake_github_api,
            )

            self.assertTrue(res["github_api_enabled"])
            self.assertEqual(len(res["cleaned_episodes"]), 1)
            summary = res["cleaned_episodes"][0]["summary"]
            self.assertEqual(summary["github_artifacts_deleted"], 1)
            self.assertEqual(summary["github_artifact_bytes_freed"], 4_200_000)
            self.assertEqual(summary["github_release_assets_deleted"], 1)
            self.assertEqual(summary["github_release_bytes_freed"], 4_000_000)
            self.assertEqual(res["total_bytes_freed"], 8_200_000)

            delete_urls = [u for m, u in calls if m == "DELETE"]
            self.assertIn(
                "https://api.github.com/repos/deepakshinde231962-ctrl/automation/actions/artifacts/101",
                delete_urls,
            )
            self.assertIn(
                "https://api.github.com/repos/deepakshinde231962-ctrl/automation/releases/assets/501",
                delete_urls,
            )
            # Ensure unrelated episode artifact (102) and non-media text asset (502) were NOT deleted
            self.assertFalse(any(u.endswith("/102") or u.endswith("/502") for u in delete_urls))


if __name__ == "__main__":
    unittest.main()
