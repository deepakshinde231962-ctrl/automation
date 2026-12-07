"""The doctor must protect winners and only ever name clearly weaker duplicates."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import channel_doctor_dupes as doc  # noqa: E402


def vid(i, title, views, privacy="public", published="2026-12-01T00:00:00Z"):
    return {"id": i, "title": title, "views": views, "privacy": privacy,
            "published_at": published, "description": "", "tags": [], "duration": "PT55S",
            "likes": 0, "comments": 0}


def test_same_episode_twice_is_a_duplicate():
    videos = [
        vid("a", "Medical Bill = ₹0 Savings? 90% लोग ये Emergency Mistake करते हैं!", 1200),
        vid("b", "Medical Bill = ₹0 Savings? 90% लोग ये Emergency Mistake करते हैं! #shorts", 40,
            published="2026-12-07T09:00:00Z"),
    ]
    groups = doc.find_duplicates(videos)
    assert len(groups) == 1
    assert groups[0][0]["id"] == "a", "the stronger copy must be first"


def test_different_episodes_are_not_duplicates():
    videos = [
        vid("a", "4% monthly return scam exposed", 900),
        vid("b", "UPI micro leak destroys savings", 700),
    ]
    assert doc.find_duplicates(videos) == []


def test_winners_are_protected():
    videos = [vid(str(i), f"Episode {i} title unique", v) for i, v in
              enumerate([100, 200, 300, 400, 500, 1000])]
    verdict = doc.judge(videos)
    protected = {v["id"] for v in verdict["protected"]}
    assert "5" in protected
    assert verdict["protect_floor"] > 0
    # the weakest video must never be protected at the expense of the best one
    assert "0" not in protected


def test_removable_never_includes_the_stronger_copy():
    videos = [
        vid("keep", "Emergency fund mistake 90%", 5000),
        vid("dup", "Emergency fund mistake 90% #shorts", 100, published="2026-12-07T09:00:00Z"),
    ]
    verdict = doc.judge(videos)
    ids = {r["id"] for r in verdict["removable"]}
    assert ids == {"dup"}
    assert verdict["removable"][0]["keep_id"] == "keep"


def test_copies_with_similar_views_are_left_alone():
    # Both perform: removing either would lose a working video.
    videos = [
        vid("a", "Same exact episode title here", 1000),
        vid("b", "Same exact episode title here", 950, published="2026-12-05T00:00:00Z"),
    ]
    verdict = doc.judge(videos)
    assert verdict["removable"] == []


def test_private_videos_are_ignored():
    videos = [
        vid("a", "Title one here", 100),
        vid("b", "Title one here", 50, privacy="private"),
    ]
    assert doc.find_duplicates(videos) == []
