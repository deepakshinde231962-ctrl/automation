# YouTube token runbook (production, non-expiring)

The OAuth app is **In production**, so refresh tokens minted now have **no 7-day TTL**. They only die if
someone revokes access, presses *Back to testing*, or the client secret is rotated.

## Where the credentials live

| Secret | Shape | What it is |
|---|---|---|
| `YOUTUBE_CREDENTIALS_JSON` | `{"installed": {...}}` | the full client-secret JSON from Google Cloud Console |
| `REFRESH_TOKEN` | `1//05...` (raw string) | the long-lived refresh token |

`YOUTUBE_TOKEN_JSON` is also accepted by `build_runtime_token_payload()` but is **optional** — the code
falls back to `REFRESH_TOKEN`, which is far easier to paste into the GitHub UI.

## Minting a new token (no PKCE)

`google_auth_oauthlib.Flow` adds `code_challenge_method=S256` by default. Its `code_verifier` only exists
inside the process that built the URL, so an exchange run somewhere else fails with
`invalid_grant: Missing code verifier`. Build the consent URL **without** PKCE:

```python
flow = Flow.from_client_secrets_file(
    "config/credentials.json",
    scopes=["https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube"],
    redirect_uri="http://localhost:8123/",
    autogenerate_code_verifier=False,          # <-- the important bit
)
url, _ = flow.authorization_url(access_type="offline", prompt="consent")
```

Then:

1. Open the URL in a browser where the channel account is signed in.
2. `Advanced` → `Go to … (unsafe)` → `Continue` (the app is not verified for the *branding* screen, this is expected).
3. The browser lands on `http://localhost:8123/?...&code=4/0A...` and shows a connection error — the page
   never loads, but the URL is what matters.
4. **Copy the whole URL within ~10 minutes** — authorization codes are single-use and short-lived.
5. Exchange it with `.github/workflows/exchange-token.yml` (inputs: `code`, `client_secret_b64`) or locally:

```bash
python3 - <<'PY'
from google_auth_oauthlib.flow import Flow
flow = Flow.from_client_secrets_file("config/credentials.json",
    scopes=["https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube"],
    redirect_uri="http://localhost:8123/", autogenerate_code_verifier=False)
flow.fetch_token(code="4/0A...")
print(flow.credentials.to_json())
PY
```

6. Paste the `refresh_token` into the `REFRESH_TOKEN` secret and the client JSON into
   `YOUTUBE_CREDENTIALS_JSON`.
7. Run **Token Check** (`token-check.yml`). It must print
   `✅ TOKEN OK — authorised as Deep Explains`.

## Agent cannot write secrets

`GITHUB_TOKEN` (and the agent's own token) cannot write repository secrets — the REST endpoint returns
`403 Resource not accessible by integration`, and a workflow cannot create its own secrets. The final
paste is always done by the repository owner in
`Settings → Secrets and variables → Actions`.

## Checks that guard this

- `token-check.yml` — fast probe, opens `[TOKEN CHECK]` with the verdict.
- `auth-health.yml` — cron at 01:43 and 12:17 UTC, plus legal-URL probes.
- `publish-watchdog.yml` — verifies today's video against the **live API**, not the local receipt.
- `verify-live-video.yml` — per-video privacy/duration/description check.
- `audit-description-line1.yml` — checks description line 1 on every public video.
