"""Tests for channel_optimizer description/tag builders."""

from __future__ import annotations

import unittest


class TestSearchSnippetParagraph(unittest.TestCase):
    """The first description paragraph is the search snippet — it must lead with money + keywords."""

    def test_leads_with_money_figures_not_title_repeat(self):
        from deep_explains.channel_optimizer import _build_optimized_description

        title = "₹10 Lakh की FD पर 7% ब्याज? Inflation और Tax के बाद असल कमाई ₹0!"
        desc = _build_optimized_description(title, title, "finance", True)
        first = desc.split("\n")[0]
        self.assertTrue(first.startswith("₹10 Lakh"), first)
        self.assertIn("SIP", first)
        # must not simply be the title again
        self.assertNotEqual(first.strip(), title.strip())

    def test_includes_topic_specific_hindi_keywords(self):
        from deep_explains.channel_optimizer import _build_optimized_description

        desc = _build_optimized_description("₹50 Lakh का घर = ₹93 Lakh Cost!", "", "finance", False)
        first = desc.split("\n")[0]
        for kw in ("Personal Finance", "EMI", "Tax"):
            self.assertIn(kw, first)
        self.assertLessEqual(len(first), 420)


class TestChainLinePlacement(unittest.TestCase):
    """The binge-chain line must never take over the search snippet."""

    def test_chain_line_is_not_the_first_line(self):
        from deep_explains.channel_optimizer import _is_chain_line

        keyword_line = "₹40,000 vs ₹0 का असली गणित: बचत ₹0? Indian Personal Finance, EMI, SIP."
        stale_chain = "▶️  अगला वीडियो (Next Video): ₹50L Home Loan — https://youtu.be/x"

        # the stale chain line (with the double space seen live) is recognised and dropped
        self.assertTrue(_is_chain_line(stale_chain))
        self.assertFalse(_is_chain_line(keyword_line))

        lines = [ln for ln in f"{stale_chain}\n\n{keyword_line}\n\n🔗 जुड़े हुए".splitlines() if not _is_chain_line(ln)]
        while lines and not lines[0].strip():
            lines.pop(0)
        self.assertEqual(lines[0], keyword_line, "keyword paragraph must stay first")


class TestMoneyFigures(unittest.TestCase):
    """Snippet money contrast must keep suffixes and never truncate ₹50L into ₹50."""

    def test_lakh_suffix_survives(self):
        from deep_explains.channel_optimizer import _money_numbers_in

        self.assertEqual(_money_numbers_in("₹50L Home Loan 11 साल में ख़त्म! ₹24 Lakh बचाने के हक्स"), "₹50L vs ₹24 Lakh")

    def test_plain_amounts_pair_up(self):
        from deep_explains.channel_optimizer import _money_numbers_in

        self.assertEqual(_money_numbers_in("₹60,000 Credit Card Bill: ₹3,000 भरे"), "₹60,000 vs ₹3,000")

    def test_no_figures_is_empty(self):
        from deep_explains.channel_optimizer import _money_numbers_in

        self.assertEqual(_money_numbers_in("'4% Month Guaranteed' Trap Test"), "")


class TestFreshPublishSnippet(unittest.TestCase):
    """A brand-new upload repeats its title in the description; that must not push keywords to line 3."""

    def test_title_repeat_is_not_kept(self):
        from deep_explains.channel_optimizer import _build_optimized_description

        title = "₹50L Home Loan 11 साल में ख़त्म! ₹24 Lakh बचाने के 3 RBI Hacks"
        fresh = f"{title}\n\nकमेंट में बताएं: आपका Home Loan कितने साल का है?\n\nरोज़ाना Subscribe करें"
        out = _build_optimized_description(title, fresh, "finance", False)
        first = out.split("\n")[0]
        self.assertTrue(first.startswith("₹50L vs ₹24 Lakh"), first)
        # the title must not appear as its own paragraph right after
        paras = [p.strip() for p in out.split("\n\n") if p.strip()]
        self.assertNotEqual(paras[1] if len(paras) > 1 else "", title)


class TestChainSnippetRepair(unittest.TestCase):
    """Maintenance must repair a description where the chain line already sits on top."""

    def test_polluted_opening_is_rebuilt(self):
        from deep_explains.channel_optimizer import (
            _is_chain_line,
            _looks_like_search_snippet,
            _search_snippet_paragraph,
        )

        polluted = (
            "▶️  अगला वीडियो (Next Video): ₹50L Home Loan — https://youtu.be/x\n\n"
            "₹65 का असली गणित: ₹65 Cr वाला Janitor — पूरा हिसाब आसान हिंदी में।\n\n"
            "🔗 जुड़े हुए वीडियो ज़रूर देखें (Watch Next):"
        )
        self.assertTrue(_is_chain_line(polluted.splitlines()[0]))
        self.assertFalse(_looks_like_search_snippet(polluted.splitlines()[0]))

        lines = [ln for ln in polluted.splitlines() if not _is_chain_line(ln)]
        while lines and not lines[0].strip():
            lines.pop(0)
        self.assertFalse(_looks_like_search_snippet(lines[0]) is False)
        # the real snippet paragraph further down IS recognised, so it is not lost
        self.assertTrue(any(_looks_like_search_snippet(ln) for ln in lines))
        self.assertTrue(_search_snippet_paragraph("₹65 Cr वाला Janitor", False))


# --- publish-time snippet guard: line 1 must be the keyword/money snippet, never the title ---

GUARD_TITLE = "Atomic Habits Money Edition: 1% रोज़ का बदलाव 37× अमीर कैसे बनाता है?"
GUARD_CHAPTERS = (
    "Timestamps / Chapters:\n"
    "00:00 - शुरुआत\n"
    "02:20 - अच्छी Money Habit को आसान बनाओ\n"
    "05:58 - 20-Second Friction"
)
GUARD_POLLUTED = (
    GUARD_TITLE
    + "\n\nआज का असली Money Math: हिंदी में Indian Personal Finance, EMI, Credit Card\n\n"
    + GUARD_CHAPTERS
    + "\n\n#DeepExplains #PersonalFinanceHindi"
)
GUARD_CHAINED = "▶️ अगला वीडियो (Next Video): पिछली वीडियो देखें\n" + GUARD_POLLUTED


def test_publish_guard_replaces_title_repeat_with_money_snippet():
    from deep_explains.channel_optimizer import _looks_like_search_snippet
    from deep_explains.youtube_publisher import ensure_keyword_first_description

    out = ensure_keyword_first_description(GUARD_POLLUTED, GUARD_TITLE, False)
    first = out.splitlines()[0]
    assert first.strip() != GUARD_TITLE
    assert _looks_like_search_snippet(first)


def test_publish_guard_keeps_chapters_disclaimer_and_hashtags():
    """Losing the timestamp block would also remove YouTube's chapter markers."""
    from deep_explains.youtube_publisher import ensure_keyword_first_description

    out = ensure_keyword_first_description(GUARD_POLLUTED, GUARD_TITLE, False)
    assert "00:00 - शुरुआत" in out
    assert "02:20 - अच्छी Money Habit" in out
    assert "05:58 - 20-Second Friction" in out
    assert "#DeepExplains" in out
    assert len(out) >= len(GUARD_CHAPTERS)


def test_publish_guard_strips_a_chain_marker_off_line_one():
    from deep_explains.channel_optimizer import _looks_like_search_snippet
    from deep_explains.youtube_publisher import ensure_keyword_first_description

    out = ensure_keyword_first_description(GUARD_CHAINED, GUARD_TITLE, False)
    first = out.splitlines()[0]
    assert not first.startswith("▶️ अगला वीडियो")
    assert _looks_like_search_snippet(first)


def test_publish_guard_is_idempotent():
    from deep_explains.youtube_publisher import ensure_keyword_first_description

    once = ensure_keyword_first_description(GUARD_POLLUTED, GUARD_TITLE, False)
    twice = ensure_keyword_first_description(once, GUARD_TITLE, False)
    assert once == twice
