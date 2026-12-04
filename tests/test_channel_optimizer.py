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
