#!/usr/bin/env python3
"""One-time local helper to generate config/token.json with a permanent YouTube refresh_token.

Usage:
    python3 scripts/generate_youtube_token.py path/to/client_secret_....json

NEVER commit client_secret_*.json or config/token.json to Git (even in a private repo).
Instead, paste their JSON contents into:
    GitHub Repo -> Settings -> Secrets and variables -> Actions:
      1. YOUTUBE_CREDENTIALS_JSON  (contents of client_secret_*.json)
      2. YOUTUBE_TOKEN_JSON        (contents of config/token.json)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]


def main() -> int:
    if len(sys.argv) < 2:
        default_cred = Path("config/credentials.json")
        if default_cred.exists():
            cred_path = default_cred
        else:
            print(
                "Usage: python3 scripts/generate_youtube_token.py <path-to-client_secret.json>",
                file=sys.stderr,
            )
            return 2
    else:
        cred_path = Path(sys.argv[1]).expanduser().resolve()

    if not cred_path.exists():
        print(f"ERROR: Credentials file not found: {cred_path}", file=sys.stderr)
        return 1

    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        print(
            "Install Google OAuth packages first:\n"
            "  python3 -m pip install google-api-python-client google-auth-oauthlib",
            file=sys.stderr,
        )
        return 1

    flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    token_json = creds.to_json()
    parsed = json.loads(token_json)
    if not parsed.get("refresh_token"):
        print(
            "WARNING: Google did not return a refresh_token. "
            "Revoke previous app access at https://myaccount.google.com/permissions and re-run.",
            file=sys.stderr,
        )

    out_path = Path("config/token.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(token_json + "\n", encoding="utf-8")
    try:
        out_path.chmod(0o600)
    except OSError:
        pass

    print(f"SUCCESS: Saved local OAuth token to {out_path} (gitignored).")
    print("Next: Paste these two JSON files into GitHub Repo -> Settings -> Secrets -> Actions:")
    print(f"  1. YOUTUBE_CREDENTIALS_JSON <- {cred_path}")
    print(f"  2. YOUTUBE_TOKEN_JSON       <- {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
