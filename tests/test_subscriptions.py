"""Unsubscribe hygiene: keep-list matching must be exact enough to be safe."""

import unittest

from deep_explains.subscriptions import DEFAULT_KEEP_TITLES, is_protected, unsubscribe_all_except


class _FakeSubs:
    def __init__(self):
        self.deleted: list[str] = []
        self._list = {
            "items": [
                {"id": "sub-kaal", "snippet": {"title": "Kaal Chakra", "resourceId": {"channelId": "UC1"}}},
                {"id": "sub-kaal2", "snippet": {"title": "KAAL  CHAKRA Hindi", "resourceId": {"channelId": "UC2"}}},
                {"id": "sub-bhajan", "snippet": {"title": "Bhajan Samrat", "resourceId": {"channelId": "UC3"}}},
                {"id": "sub-game", "snippet": {"title": "Gaming Pro", "resourceId": {"channelId": "UC4"}}},
            ]
        }

    def list(self, **kwargs):
        return self

    def delete(self, **kwargs):
        return self

    def execute(self):
        return self._list

    def delete_execute(self):  # pragma: no cover - helper
        raise AssertionError("not used")


class _FakeYouTube:
    def __init__(self):
        self.sub = _FakeSubs()

    def subscriptions(self):
        return _FakeYouTube._Chain(self.sub)

    class _Chain:
        def __init__(self, sub):
            self.sub = sub
            self.mode = ""

        def list(self, **kwargs):
            self.mode = "list"
            return self

        def delete(self, id):
            self.mode = "delete"
            self.sub.deleted.append(id)
            return self

        def execute(self):
            if self.mode == "list":
                return self.sub._list
            return {}


class TestSubscriptions(unittest.TestCase):
    def test_keep_list_is_case_and_space_tolerant(self):
        for title in ["Kaal Chakra", "KAAL CHAKRA", "  kaal   chakra  ", "Kaal Chakra Hindi"]:
            self.assertTrue(is_protected(title), title)

    def test_keep_list_survives_styled_unicode_and_emoji(self):
        # Real live title uses Unicode mathematical-bold letters + a dharma-wheel emoji.
        for title in ["𝐊𝐚𝐚𝐥 𝐂𝐡𝐚𝐤𝐫𝐚☸️", "𝗞𝗮𝗮𝗹 𝗖𝗵𝗮𝗸𝗿𝗮", "Kaal Chakra ☸️"]:
            self.assertTrue(is_protected(title), title)
        for title in ["Bhajan Samrat", "Kaal", "Chakra", "", "😂 हसरा सरपंच 😂", "Dhruv Rathee"]:
            self.assertFalse(is_protected(title), title)

    def test_default_keep_list_is_only_kaal_chakra(self):
        self.assertEqual(tuple(DEFAULT_KEEP_TITLES), ("kaal chakra",))

    def test_dry_run_never_deletes(self):
        yt = _FakeYouTube()
        res = unsubscribe_all_except(yt, execute=False)
        self.assertEqual(yt.sub.deleted, [])
        self.assertEqual(res["status"], "dry_run")
        self.assertEqual(len(res["kept"]), 2)
        self.assertEqual(res["removed_count"], 2)

    def test_execute_keeps_kaal_chakra_variants(self):
        yt = _FakeYouTube()
        res = unsubscribe_all_except(yt, execute=True)
        self.assertEqual(sorted(yt.sub.deleted), ["sub-bhajan", "sub-game"])
        self.assertEqual(res["status"], "executed")
        self.assertEqual([s["title"] for s in res["kept"]], ["Kaal Chakra", "KAAL  CHAKRA Hindi"])


if __name__ == "__main__":
    unittest.main()
