"""A topic already on the channel must block a second upload, whatever its slug."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import duplicate_guard as dg  # noqa: E402


EP = {
    "episode_id": "2026-12-short-09-emergency-fund-30days",
    "title": "Medical Bill = ₹0 Savings? 90% लोग ये Emergency Mistake करते हैं!",
    "description": "Medical Bill = ₹0 Savings? 90% लोग ये Emergency Mistake करते हैं!\n\n#short #finance",
    "scenes": [{"narration": "क्या एक बड़ा हॉस्पिटल बिल आपकी पूरी बचत ज़ीरो कर सकता है? अस्सी परसेंट भारतीय परिवार इमरजेंसी फंड न होने से सीधे क्रेडिट कार्ड के जाल में फंस जाते हैं।"}],
}


def live(vid, title, desc="", views=10, privacy="public"):
    return {"id": vid, "title": title, "description": desc, "views": views, "privacy": privacy}


def test_same_title_blocks_even_with_a_different_slug():
    existing = [live("seh--xYdxng", EP["title"], views=13)]
    assert dg.already_published(EP, existing)["id"] == "seh--xYdxng"


def test_decorated_title_still_matches():
    existing = [live("x", EP["title"] + " #shorts", views=5)]
    assert dg.already_published(EP, existing) is not None


def test_different_episode_is_allowed():
    existing = [live("x", "₹10 Lakh की FD पर 7% ब्याज? Inflation और Tax के बाद असली कमाई", views=59)]
    assert dg.already_published(EP, existing) is None


def test_private_video_does_not_block_a_real_publish():
    existing = [live("x", EP["title"], privacy="private")]
    assert dg.already_published(EP, existing) is None


def test_empty_channel_allows_the_publish():
    assert dg.already_published(EP, []) is None


def test_a_shared_description_template_does_not_mean_the_same_video():
    # Every episode's description opens with the same generated boilerplate, so comparing descriptions
    # matched unrelated videos and blocked new ones. Only the title identifies an episode.
    other = {"id": "y", "title": "Totally Different Wording Here", "views": 9,
             "privacy": "public", "description": EP["description"]}
    assert dg.already_published(EP, [other]) is None


def test_direct_vs_regular_is_not_a_duplicate_of_a_different_fund_shorts():
    # This false positive blocked a brand-new video: both titles contained "direct", "regular", "fund".
    a = "'Regular' लिखा तो ₹18L गायब! Direct vs Regular Mutual Fund"
    b = "₹10K/महीना × 20 साल: FD vs Gold vs SIP — असली Indian Data!"
    assert dg.titles_match(a, b) is False


def test_a_title_always_matches_itself():
    t = "'Regular' लिखा तो ₹18L गायब! Direct vs Regular Mutual Fund"
    assert dg.titles_match(t, t) is True


def test_same_episode_with_a_different_tail_still_matches():
    a = "Medical Bill = ₹0 Savings? 90% Emergency Mistake"
    b = "Medical Bill = ₹0 Savings? 90% लोग ये Emergency Mistake करते हैं! #shorts"
    assert dg.titles_match(a, b) is True


def test_unrelated_titles_do_not_match():
    a = "SIP 5 साल Late? ₹1.49 Crore गायब! Age 25 vs 30 का सच"
    b = "₹50,000 Salary पर ₹10 Lakh की Car? बैंक खुश"
    assert dg.titles_match(a, b) is False


def test_guard_allows_the_publish_when_it_cannot_reach_a_verdict(monkeypatch):
    # Every internal failure used to propagate and stop the publish, so a bug in the safety net cost whole
    # days of content. A guard that cannot prove a duplicate must never block a new video.
    def boom(*_a, **_k):
        raise RuntimeError("channel read exploded")

    monkeypatch.setattr(dg, "already_published", boom)
    monkeypatch.delenv("DUPLICATE_GUARD_OFF", raising=False)
    monkeypatch.setenv("GITHUB_OUTPUT", "/dev/null")
    assert dg.guard({"title": "anything", "scenes": []}) == 0


def test_guard_never_raises_on_a_broken_episode(monkeypatch):
    monkeypatch.delenv("DUPLICATE_GUARD_OFF", raising=False)
    monkeypatch.setenv("GITHUB_OUTPUT", "/dev/null")
    assert dg.guard({}) == 0


def test_guard_records_a_receipt_for_an_already_live_video(monkeypatch, tmp_path):
    # Live videos uploaded before receipts existed (or whose receipt commit was lost) kept being handed to
    # the factory by selection, which burned whole days - Wednesdays included - on blocked duplicates.
    # The guard has just proven the video exists, so it records that proof where selection looks for it.
    import json
    import sys as _sys
    import types as _types

    fake = _types.ModuleType("channel_doctor_dupes")
    fake.client = lambda: object()
    fake.all_uploads = lambda _c: [{
        "id": "LgE6gr-rPtY", "title": "2027 Money Masterclass: Financial Freedom Steps",
        "privacy": "public", "views": 16, "published_at": "2026-12-02T10:00:00Z",
    }]
    monkeypatch.setitem(_sys.modules, "channel_doctor_dupes", fake)
    monkeypatch.chdir(tmp_path)
    (tmp_path / "approvals").mkdir()
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out.txt"))
    monkeypatch.delenv("DUPLICATE_GUARD_OFF", raising=False)

    ep = {"episode_id": "2027-01-long-13-complete-2027-indian-investor-masterclass",
          "title": "2027 Money Masterclass: Financial Freedom Steps"}
    assert dg.guard(ep) == 1

    receipt = json.loads((tmp_path / "approvals" / f"{ep['episode_id']}.published.json").read_text(encoding="utf-8"))
    assert receipt["youtube_video_id"] == "LgE6gr-rPtY"
    assert receipt["published_at_utc"] == "2026-12-02T10:00:00Z"

    # A second verdict must not overwrite the reconciled receipt.
    assert dg.guard(ep) == 1
    again = json.loads((tmp_path / "approvals" / f"{ep['episode_id']}.published.json").read_text(encoding="utf-8"))
    assert again == receipt
