#!/usr/bin/env python3
"""One-shot OAuth helper: starts a local callback server, prints the consent URL,
then exchanges the returned code for a refresh token and writes config/token.json.

Run by the agent inside the sandbox so the owner only has to click Allow.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

from google_auth_oauthlib.flow import Flow

CLIENT_SECRET = pathlib.Path("config/credentials.json")
OUT = pathlib.Path("config/token.json")
PORT = 8123
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]


def main() -> int:
    flow = Flow.from_client_secrets_file(
        str(CLIENT_SECRET),
        scopes=SCOPES,
        redirect_uri=f"http://localhost:{PORT}/",
    )
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    print("AUTH_URL_BEGIN")
    print(auth_url)
    print("AUTH_URL_END", flush=True)

    print("waiting for the browser to hit the callback...", flush=True)
    code = None
    deadline = time.time() + 1800
    while time.time() < deadline:
        f = pathlib.Path("/tmp/oauth_code.txt")
        if f.exists() and f.read_text().strip():
            code = f.read_text().strip()
            break
        time.sleep(1)
    if not code:
        print("TIMEOUT: no authorization code received")
        return 1

    flow.fetch_token(code=code)
    creds = flow.credentials
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(
            {
                "token": creds.token,
                "refresh_token": creds.refresh_token,
                "token_uri": creds.token_uri,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "scopes": list(creds.scopes or SCOPES),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    rt = creds.refresh_token or ""
    print(f"SUCCESS refresh_token={rt[:14]}... len={len(rt)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
