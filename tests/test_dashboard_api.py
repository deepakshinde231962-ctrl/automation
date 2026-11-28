"""Integration tests for Deep Explains Studio HTTP dashboard endpoints."""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request

from deep_explains.dashboard import create_server


class TestDashboardAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path: str) -> tuple[int, str, bytes]:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()

    def test_core_routes_and_previews(self) -> None:
        code, ct, body = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ct)
        self.assertIn(b"Deep Explains Studio", body)

        code, _, raw = self._get("/api/audit")
        self.assertEqual(code, 200)
        audit = json.loads(raw.decode("utf-8"))
        self.assertEqual(len(audit["observed_videos"]), 13)

        code, _, raw = self._get("/api/episodes")
        self.assertEqual(code, 200)
        eps = json.loads(raw.decode("utf-8"))
        self.assertGreaterEqual(len(eps), 2)
        self.assertTrue(all(e["qc_passed"] for e in eps))

        code, ct, body = self._get("/preview/2026-11-short-01-credit-card-trap/player.html")
        self.assertEqual(code, 200)
        self.assertIn("text/html", ct)
        self.assertIn(b"__HYPERFRAMES_SEEK__", body)

        code, ct, body = self._get("/preview/2026-11-short-01-credit-card-trap/thumbnail.svg")
        self.assertEqual(code, 200)
        self.assertIn("image/svg+xml", ct)
        self.assertIn(b"<svg", body)

    def test_live_qc_endpoint(self) -> None:
        payload = json.dumps(
            {
                "title": "Test (Ep 5)",
                "format": "long",
                "duration_seconds": 210,
                "narration": "अगला दृश्य। दबासीर की कहानी।",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/qc",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        self.assertFalse(data["passed"])
        codes = {f["code"] for f in data["findings"]}
        self.assertIn("LEAKED_STAGE_DIRECTION", codes)
        self.assertIn("SERIES_TITLE_KILLER", codes)


if __name__ == "__main__":
    unittest.main()
