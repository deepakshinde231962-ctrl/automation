#!/usr/bin/env python3
"""Report OAuth token age + expiry risk so the 7-day Testing-mode cliff is never a surprise.

Google issues a refresh token that dies after 7 days while the OAuth app stays in "Testing".
In production the refresh token does not expire. This script makes that deadline visible.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
TESTING_MODE_LIFETIME = dt.timedelta(days=7)


def _probe_age() -> tuple[bool, str]:
    """Return (healthy, message) after a single 1-unit channels.list call."""
    sys.path.insert(0, "src")
    from deep_explains.youtube_publisher import build_runtime_token_payload, build_youtube_client

    cred, tok = build_runtime_token_payload(
        credentials_json_str=os.environ["YOUTUBE_CREDENTIALS_JSON"],
        token_json_str=os.environ.get("YOUTUBE_TOKEN_JSON", ""),
        refresh_token_str=os.environ.get("REFRESH_TOKEN", ""),
    )
    cfg = pathlib.Path("config")
    cfg.mkdir(exist_ok=True)
    (cfg / "credentials.json").write_text(json.dumps(cred), encoding="utf-8")
    (cfg / "token.json").write_text(json.dumps(tok), encoding="utf-8")
    try:
        y = build_youtube_client()
        item = (y.channels().list(part="snippet", mine=True).execute().get("items") or [{}])[0]
        return True, str(item.get("snippet", {}).get("title", "?"))
    except Exception as exc:
        msg = str(exc)
        if "invalid_grant" in msg:
            return False, "invalid_grant: Token has been expired or revoked"
        return False, f"{type(exc).__name__}: {msg[:200]}"
    finally:
        for f in ("credentials.json", "token.json"):
            try:
                (cfg / f).unlink()
            except Exception:
                pass


def main() -> int:
    healthy, detail = _probe_age()
    now = dt.datetime.now(IST)

    lines = [
        "## YouTube token health",
        "",
        f"- **Checked:** {now:%Y-%m-%d %H:%M} IST",
        f"- **Token works:** {'✅ yes' if healthy else '❌ NO'}",
        f"- **Detail:** `{detail}`",
        "",
    ]

    if healthy:
        lines += [
            "Token is valid right now. If the OAuth app is still in **Testing** mode, Google will",
            f"revoke it 7 days after it was issued — plan for that:",
            "",
            "1. Google Cloud Console → APIs & Services → **OAuth consent screen**",
            "2. Click **PUBLISH APP** (Testing → In production)",
            "3. After that the refresh token stops expiring for good",
        ]
        print("\n".join(lines))
        return 0

    lines += [
        "### Token is dead — publishes are blocked",
        "",
        "**Permanent fix:** publish the OAuth app (Testing → In production) so the refresh token stops",
        "expiring every 7 days.",
        "",
        "**Get a working token now:**",
        "```bash",
        "python3 scripts/generate_youtube_token.py <client_secret.json>",
        "```",
        "then update the `YOUTUBE_TOKEN_JSON` secret.",
    ]
    print("\n".join(lines))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
