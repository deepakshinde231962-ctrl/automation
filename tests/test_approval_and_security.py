"""Tests for human approval gate, tamper detection, paid API gate & secret scanner."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from deep_explains.security import PaidProviderBlockedError
from deep_explains.tts_provider import synthesize_narration
from deep_explains.youtube_publisher import UploadBlockedError, create_approval, upload_video

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import security_check  # noqa: E402


class TestApprovalAndSecurity(unittest.TestCase):
    def test_upload_blocked_without_approval(self) -> None:
        ep_dir = ROOT / "episodes" / "2026-11-short-01-credit-card-trap"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(UploadBlockedError):
                upload_video(ep_dir, dry_run=True, approvals_dir=Path(tmp))

    def test_approval_tamper_and_public_privacy_gates(self) -> None:
        src_ep = ROOT / "episodes" / "2026-11-short-01-credit-card-trap"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ep_copy = tmp_path / "ep"
            shutil.copytree(src_ep, ep_copy)
            approvals = tmp_path / "approvals"

            # Approve for PRIVATE only
            create_approval(ep_copy / "episode.json", approved_by="Deepak", allow_public=False, approvals_dir=approvals)

            # Private dry-run succeeds
            res = upload_video(ep_copy, privacy_status="private", dry_run=True, approvals_dir=approvals)
            self.assertEqual(res["status"], "dry_run_ready")

            # Public upload still BLOCKED
            with self.assertRaises(UploadBlockedError):
                upload_video(ep_copy, privacy_status="public", dry_run=True, approvals_dir=approvals)

            # Mutating episode.json invalidates approval via SHA-256 mismatch
            ep_data = json.loads((ep_copy / "episode.json").read_text(encoding="utf-8"))
            ep_data["pinned_comment"] = "Modified after approval!"
            (ep_copy / "episode.json").write_text(json.dumps(ep_data, ensure_ascii=False), encoding="utf-8")

            with self.assertRaises(UploadBlockedError):
                upload_video(ep_copy, privacy_status="private", dry_run=True, approvals_dir=approvals)

    def test_paid_tts_blocked_without_explicit_permission(self) -> None:
        ep = json.loads(
            (ROOT / "episodes" / "2026-11-short-01-credit-card-trap" / "episode.json").read_text(
                encoding="utf-8"
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(PaidProviderBlockedError):
                synthesize_narration(ep, output_dir=Path(tmp), provider="elevenlabs", allow_paid=False)

    def test_workspace_has_zero_leaked_secrets(self) -> None:
        findings = security_check.scan_workspace(ROOT)
        self.assertEqual(findings, [], f"Unexpected secret findings: {findings}")

    def test_secret_scanner_detects_oauth_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake = tmp_path / "client_secret_test.json"
            fake_secret = "GOCSPX" + "-fakeTestSecret123456"
            fake.write_text(
                json.dumps({"installed": {"client_id": "abc", "client_secret": fake_secret}}),
                encoding="utf-8",
            )
            findings = security_check.scan_workspace(tmp_path)
            self.assertTrue(len(findings) >= 1)


if __name__ == "__main__":
    unittest.main()
