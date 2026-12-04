"""Tests for topic-wise YouTube playlist classification, deduped sync & graceful scope fallback."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from deep_explains.daily_factory import TOPIC_BANK_PATH
from deep_explains.playlist_manager import (
    add_video_to_topic_playlist,
    classify_episode_playlist,
    load_playlist_catalog,
    sync_all_topic_playlists,
)

ROOT = Path(__file__).resolve().parent.parent


class _FakeReq:
    def __init__(self, result: dict[str, Any] | None = None, error: Exception | None = None) -> None:
        self._result = result or {}
        self._error = error

    def execute(self) -> dict[str, Any]:
        if self._error:
            raise self._error
        return self._result


class _FakePlaylistsResource:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.created: list[dict[str, Any]] = []
        self.existing: list[dict[str, Any]] = []
        self.fail_with = fail_with

    def list(self, **_kwargs: Any) -> _FakeReq:
        return _FakeReq({"items": list(self.existing)}, error=self.fail_with)

    def insert(self, part: str, body: dict[str, Any]) -> _FakeReq:
        if self.fail_with:
            return _FakeReq(error=self.fail_with)
        pid = f"PL_TEST_{len(self.created) + 1:02d}"
        item = {"id": pid, "snippet": body["snippet"], "status": body["status"]}
        self.created.append(item)
        self.existing.append(item)
        return _FakeReq(item)


class _FakePlaylistItemsResource:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.items_by_pl: dict[str, list[str]] = {}
        self.insert_calls: list[tuple[str, str]] = []
        self.fail_with = fail_with

    def list(self, playlistId: str, **_kwargs: Any) -> _FakeReq:
        vids = self.items_by_pl.get(playlistId, [])
        items = [{"snippet": {"resourceId": {"videoId": v}}} for v in vids]
        return _FakeReq({"items": items}, error=self.fail_with)

    def insert(self, part: str, body: dict[str, Any]) -> _FakeReq:
        if self.fail_with:
            return _FakeReq(error=self.fail_with)
        pid = body["snippet"]["playlistId"]
        vid = body["snippet"]["resourceId"]["videoId"]
        self.items_by_pl.setdefault(pid, []).append(vid)
        self.insert_calls.append((pid, vid))
        return _FakeReq({"id": f"ITEM_{len(self.insert_calls)}"})


class _FakeYouTube:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self._pl = _FakePlaylistsResource(fail_with=fail_with)
        self._pli = _FakePlaylistItemsResource(fail_with=fail_with)

    def playlists(self) -> _FakePlaylistsResource:
        return self._pl

    def playlistItems(self) -> _FakePlaylistItemsResource:
        return self._pli


class TestTopicPlaylists(unittest.TestCase):
    def test_all_73_episodes_classify_into_all_6_topic_playlists(self) -> None:
        catalog = load_playlist_catalog()
        self.assertEqual(len(catalog["playlists"]), 6)

        counts: dict[str, int] = {p["key"]: 0 for p in catalog["playlists"]}
        total = 0
        for ep_json in sorted((ROOT / "episodes").glob("*/episode.json")):
            ep = json.loads(ep_json.read_text(encoding="utf-8"))
            pl = classify_episode_playlist(ep)
            counts[pl["key"]] += 1
            total += 1
        bank = json.loads(TOPIC_BANK_PATH.read_text(encoding="utf-8"))
        for spec in bank["topics"]:
            pl = classify_episode_playlist(spec)
            counts[pl["key"]] += 1
            total += 1

        self.assertGreaterEqual(total, 73)
        for key, count in counts.items():
            self.assertGreaterEqual(count, 4, f"Playlist '{key}' has too few mapped episodes: {count}")

    def test_sync_creates_playlists_without_duplicates_and_backfills_published(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            state_path = tmp_path / "playlists.state.json"
            approvals_dir = tmp_path / "approvals"
            approvals_dir.mkdir()
            (approvals_dir / "2026-11-short-01-credit-card-trap.published.json").write_text(
                json.dumps(
                    {
                        "episode_id": "2026-11-short-01-credit-card-trap",
                        "video_id": "0FcskBCT1Oc",
                    }
                ),
                encoding="utf-8",
            )

            yt = _FakeYouTube()
            res1 = sync_all_topic_playlists(
                youtube=yt,
                privacy_status="public",
                execute=True,
                state_path=state_path,
                approvals_dir=approvals_dir,
            )
            self.assertEqual(res1["status"], "synced")
            self.assertEqual(res1["created_count"], 6)
            self.assertEqual(len(yt._pl.created), 6)
            self.assertEqual(len(res1["backfilled_videos"]), 1)
            self.assertEqual(res1["backfilled_videos"][0]["playlist_key"], "credit-card-loan-traps")
            self.assertEqual(res1["backfilled_videos"][0]["playlist_status"], "added")

            # Second sync must reuse all 6 playlists & skip already-present video (idempotent!)
            res2 = sync_all_topic_playlists(
                youtube=yt,
                privacy_status="public",
                execute=True,
                state_path=state_path,
                approvals_dir=approvals_dir,
            )
            self.assertEqual(res2["created_count"], 0)
            self.assertEqual(res2["reused_count"], 6)
            self.assertEqual(res2["backfilled_videos"][0]["playlist_status"], "already_in_playlist")
            self.assertEqual(len(yt._pli.insert_calls), 1)

    def test_add_video_to_playlist_gracefully_handles_insufficient_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            yt = _FakeYouTube(fail_with=RuntimeError("HttpError 403 insufficientPermissions"))
            res = add_video_to_topic_playlist(
                youtube=yt,
                video_id="VID123",
                episode="2026-11-short-01-credit-card-trap",
                state_path=Path(tmp) / "playlists.state.json",
            )
            self.assertEqual(res["playlist_key"], "credit-card-loan-traps")
            self.assertTrue(res["playlist_status"].startswith("skipped"))


if __name__ == "__main__":
    unittest.main()


class TestPlaylistDescriptionRefresh(unittest.TestCase):
    """Playlist copy is a top search-ranking surface — improved wording must actually reach YouTube."""

    class _Fake:
        def __init__(self, live_desc):
            self.live_desc = live_desc
            self.updated = None

        def playlists(self):
            return self

        def list(self, **kw):
            return self

        def update(self, part, body):
            self.updated = body
            return self

        def execute(self):
            return {
                "items": [
                    {
                        "id": "PLTEST",
                        "snippet": {"title": "Credit Card, EMI & Loan Traps Exposed (Hindi)", "description": self.live_desc},
                    }
                ]
            }

    def _spec(self):
        return {
            "key": "credit-card-loan-traps",
            "title": "Credit Card, EMI & Loan Traps Exposed (Hindi)",
            "description": "BRAND NEW keyword-rich copy " * 20,
            "keywords": ["credit card"],
        }

    def test_stale_description_gets_updated(self):
        from deep_explains.playlist_manager import ensure_topic_playlist_id

        fake = self._Fake("old thin copy")
        pid, created = ensure_topic_playlist_id(
            youtube=fake,
            playlist_spec=self._spec(),
            existing_by_title={"credit card, emi & loan traps exposed (hindi)": "PLTEST"},
            state_path=Path("/tmp/_pl_state_refresh.json"),
        )
        self.assertEqual(pid, "PLTEST")
        self.assertFalse(created)
        self.assertIsNotNone(fake.updated, "live description was not refreshed")
        self.assertTrue(fake.updated["snippet"]["description"].startswith("BRAND NEW"))

    def test_matching_description_is_not_rewritten(self):
        from deep_explains.playlist_manager import ensure_topic_playlist_id

        spec = self._spec()
        fake = self._Fake(spec["description"])
        ensure_topic_playlist_id(
            youtube=fake,
            playlist_spec=spec,
            existing_by_title={"credit card, emi & loan traps exposed (hindi)": "PLTEST"},
            state_path=Path("/tmp/_pl_state_refresh2.json"),
        )
        self.assertIsNone(fake.updated, "uneccesary write on an already-correct playlist")
