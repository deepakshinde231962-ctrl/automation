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
