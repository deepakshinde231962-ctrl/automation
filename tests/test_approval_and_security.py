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
from deep_explains.youtube_publisher import (
    UploadBlockedError,
    build_runtime_token_payload,
    create_approval,
    upload_video,
)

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

    def test_scheduled_publish_at_requires_private_and_sets_publishat(self) -> None:
        """Advance-scheduling (bulk_schedule) relies on publishAt + private:
        the payload must carry publishAt verbatim, and publishAt with public
        must be blocked before any API call (YouTube would reject it anyway)."""
        src_ep = ROOT / "episodes" / "2026-11-short-01-credit-card-trap"
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            ep_copy = tmp_path / "ep"
            shutil.copytree(src_ep, ep_copy)
            approvals = tmp_path / "approvals"
            create_approval(ep_copy / "episode.json", approved_by="Deepak", allow_public=True, approvals_dir=approvals)

            res = upload_video(
                ep_copy,
                privacy_status="private",
                dry_run=True,
                approvals_dir=approvals,
                publish_at="2027-01-01T04:00:00Z",
            )
            status = res["payload_preview"]["status"]
            self.assertEqual(status["publishAt"], "2027-01-01T04:00:00Z")
            self.assertEqual(status["privacyStatus"], "private")

            with self.assertRaises(UploadBlockedError):
                upload_video(
                    ep_copy,
                    privacy_status="public",
                    dry_run=True,
                    approvals_dir=approvals,
                    publish_at="2027-01-01T04:00:00Z",
                )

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

    def test_runtime_token_builder_supports_refresh_token_and_token_json(self) -> None:
        creds_json = json.dumps(
            {
                "installed": {
                    "client_id": "test-client-id.apps.googleusercontent.com",
                    "client_secret": "test-client-secret-placeholder",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        )
        # 1. Raw REFRESH_TOKEN secret string
        cred1, tok1 = build_runtime_token_payload(creds_json, refresh_token_str="1//0test-refresh-token-value")
        self.assertIn("installed", cred1)
        self.assertIsNone(tok1["token"])
        self.assertEqual(tok1["refresh_token"], "1//0test-refresh-token-value")
        self.assertEqual(tok1["client_id"], "test-client-id.apps.googleusercontent.com")
        self.assertEqual(tok1["client_secret"], "test-client-secret-placeholder")
        self.assertEqual(tok1["token_uri"], "https://oauth2.googleapis.com/token")

        # 2. Full tokens.json using access_token + flat credentials JSON normalization
        flat_creds = json.dumps({"client_id": "flat-cid", "client_secret": "flat-csec"})
        cred2, tok2 = build_runtime_token_payload(
            flat_creds,
            token_json_str=json.dumps({"access_token": "ya29.test", "refresh_token": "1//0rt-json"}),
        )
        self.assertEqual(cred2["installed"]["client_id"], "flat-cid")
        self.assertEqual(tok2["token"], "ya29.test")
        self.assertEqual(tok2["refresh_token"], "1//0rt-json")
        self.assertEqual(tok2["client_id"], "flat-cid")

        # 3. Non-JSON single string in YOUTUBE_CREDENTIALS_JSON raises clear redacted guidance
        with self.assertRaises(UploadBlockedError) as ctx:
            build_runtime_token_payload("not-a-json-string", refresh_token_str="1//0rt")
        self.assertIn("not valid JSON", str(ctx.exception))
        self.assertNotIn("not-a-json-string", str(ctx.exception))

        # 4. Nested {"youtube": {...}} wrapper (e.g. config/tokens.json) supported in both secrets
        nested_creds = json.dumps(
            {
                "youtube": {
                    "client_id": "nested-cid",
                    "client_secret": "nested-csec",
                    "refresh_token": "1//0nested-rt",
                }
            }
        )
        cred4, tok4 = build_runtime_token_payload(nested_creds, refresh_token_str=nested_creds)
        self.assertEqual(cred4["installed"]["client_id"], "nested-cid")
        self.assertEqual(tok4["refresh_token"], "1//0nested-rt")

        # 5. Missing both token secrets raises UploadBlockedError
        with self.assertRaises(UploadBlockedError):
            build_runtime_token_payload(creds_json)


if __name__ == "__main__":
    unittest.main()
