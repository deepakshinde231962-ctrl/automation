"""A single bracket must never fail a publish again."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deep_explains.youtube_text import (  # noqa: E402
    clean_description, clean_tags, clean_title, problems,
)


def test_the_exact_string_that_broke_a_publish():
    bad = "कम रकम से आज शुरू करना > बड़ी रकम से 5 साल बाद शुरू करना"
    fixed = clean_description(bad)
    assert ">" not in fixed
    assert problems(fixed) == []
    assert "तुलना" in fixed, "the comparison must survive as words, not vanish"


def test_less_than_becomes_prose():
    assert "<" not in clean_description("returns < 8% हैं")


def test_real_markup_like_text_is_neutralised():
    out = clean_description("<b>bold</b>")
    assert "<" not in out and ">" not in out
    assert "bold" in out, "the word must survive, only the brackets change"


def test_normal_hindi_is_untouched():
    text = "₹60,000 Credit Card Bill: ₹3,000 भरे पर कर्ज़ सिर्फ़ ₹900 घटा!\n\n#Shorts #Finance"
    assert clean_description(text) == text


def test_double_spaces_collapsed():
    assert "  " not in clean_description("a > b")


def test_overlong_description_is_trimmed():
    out = clean_description("x" * 6000)
    assert len(out) <= 5000


def test_title_brackets_removed():
    assert ">" not in clean_title("SIP Late? ₹1.49 Cr > ₹6 Lakh")


def test_tags_are_deduped_and_bracketed_ones_cleaned():
    tags = ["sip hindi", "sip hindi", "a > b", "x" * 80]
    out = clean_tags(tags)
    assert out.count("sip hindi") == 1
    assert all(">" not in t for t in out)
    assert all(len(t) <= 60 for t in out)


def test_problems_flags_what_the_api_hates():
    assert problems("a > b") == ["contains '>'"]
    assert problems("a < b") == ["contains '<'"]
    assert problems("clean text") == []
