"""Security, secret-hygiene, OAuth structure verification, and paid-API guardrails."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent


class PaidProviderBlockedError(RuntimeError):
    """Raised when a paid API/provider is requested without explicit permission."""


PAID_PROVIDER_COST_ESTIMATES: dict[str, str] = {
    "elevenlabs": "~$0.15-$0.30 per 1,000 chars (~₹12-₹35 per 50s Hindi Short)",
    "openai": "~$0.01-$0.15 per script / ~$0.04-$0.08 per generated image",
    "openrouter": "Model-dependent (~$0.005-$0.20 per script; verify model rate first)",
    "kling": "~$0.25-$1.50 per 5-10s AI video clip",
    "minimax_cloud": "~$0.25-$0.80 per clip (local FreeVideo MiniMax H3 is FREE on RTX 30xx+)",
}


def require_paid_approval(provider: str, allow_paid: bool = False) -> None:
    """Block paid providers unless explicitly approved via flag + env."""
    env_allowed = os.environ.get("ALLOW_PAID_APIS", "false").strip().lower() == "true"
    if allow_paid or env_allowed:
        return
    estimate = PAID_PROVIDER_COST_ESTIMATES.get(
        provider.lower(), "Paid usage fee applies — verify provider pricing first"
    )
    raise PaidProviderBlockedError(
        f"Paid provider '{provider}' is BLOCKED by default.\n"
        f"Estimated cost: {estimate}\n"
        f"To proceed after reviewing cost, pass --allow-paid or set ALLOW_PAID_APIS=true in local .env.\n"
        f"Free alternatives available: edge-tts, omnivoice, voicestudio, hyperframes, cinematic-skill."
    )


@dataclass
class OAuthStatus:
    exists: bool
    path: str
    oauth_type: str | None
    valid_desktop_format: bool
    token_exists: bool
    message: str


def inspect_oauth_credentials(
    credentials_path: Path | None = None, token_path: Path | None = None
) -> OAuthStatus:
    """Safely verify local OAuth JSON structure WITHOUT exposing any secret values."""
    cred = credentials_path or (ROOT_DIR / os.environ.get("YOUTUBE_CLIENT_SECRETS_FILE", "config/credentials.json"))
    tok = token_path or (ROOT_DIR / os.environ.get("YOUTUBE_TOKEN_FILE", "config/token.json"))
    rel_cred = str(cred.relative_to(ROOT_DIR)) if cred.is_relative_to(ROOT_DIR) else str(cred)

    if not cred.exists():
        return OAuthStatus(
            exists=False,
            path=rel_cred,
            oauth_type=None,
            valid_desktop_format=False,
            token_exists=tok.exists(),
            message=(
                f"Not configured locally ({rel_cred} not found). "
                "Place your Google Desktop OAuth JSON at config/credentials.json (gitignored)."
            ),
        )

    try:
        data: Any = json.loads(cred.read_text(encoding="utf-8"))
    except Exception:
        return OAuthStatus(
            exists=True,
            path=rel_cred,
            oauth_type=None,
            valid_desktop_format=False,
            token_exists=tok.exists(),
            message="File exists but is not valid JSON.",
        )

    if not isinstance(data, dict):
        return OAuthStatus(
            exists=True,
            path=rel_cred,
            oauth_type=None,
            valid_desktop_format=False,
            token_exists=tok.exists(),
            message="Invalid OAuth JSON root object.",
        )

    if "installed" in data and isinstance(data["installed"], dict):
        required = {"client_id", "client_secret", "auth_uri", "token_uri"}
        has_all = required.issubset(data["installed"].keys())
        return OAuthStatus(
            exists=True,
            path=rel_cred,
            oauth_type="installed (Desktop App)",
            valid_desktop_format=has_all,
            token_exists=tok.exists(),
            message=(
                "Valid Desktop OAuth JSON detected locally (secret values redacted)."
                if has_all
                else "Desktop OAuth JSON is missing required keys."
            ),
        )

    if "web" in data:
        return OAuthStatus(
            exists=True,
            path=rel_cred,
            oauth_type="web",
            valid_desktop_format=False,
            token_exists=tok.exists(),
            message=(
                "Found 'web' OAuth JSON — YouTube local CLI requires a 'Desktop app' ('installed') OAuth client."
            ),
        )

    return OAuthStatus(
        exists=True,
        path=rel_cred,
        oauth_type="unknown",
        valid_desktop_format=False,
        token_exists=tok.exists(),
        message="Unrecognized OAuth JSON format.",
    )
