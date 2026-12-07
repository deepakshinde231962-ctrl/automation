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


def test_same_opening_description_blocks_even_if_the_title_differs():
    existing = [live("y", "Totally Different Wording Here", desc=EP["description"])]
    assert dg.already_published(EP, existing) is not None
