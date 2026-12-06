> **Current state (2026-12-06):** the OAuth app is **In production** and a production refresh token is
> installed. See [`token-runbook.md`](token-runbook.md) for the exact no-PKCE mint procedure and the
> secrets layout. This page keeps the longer historical walkthrough.

# YouTube OAuth Token — why it died and how to make it permanent

## What happened

`RefreshError: invalid_grant: Token has been expired or revoked`

First publish with that token: **2026-11-29 08:40 IST**
Last successful publish: **2026-12-05 00:58 IST** — then it died on **2026-12-06 ~08:40 IST**

That is almost exactly **7 days**. This is not a bug in the repo. It is Google's rule:

| OAuth consent screen status | Refresh token lifetime |
|---|---|
| **Testing** | **7 days** |
| **In production** | No expiry (until the user revokes access) |

So the token was always going to die on day 7. The fix is to publish the OAuth app.

---

## Permanent fix — publish the OAuth app (~5 minutes)

**The console UI changed in 2025.** Google split the old "OAuth consent screen" into the
**Google Auth Platform** with separate Branding / Audience / Data access pages, so walkthroughs that
say "OAuth consent screen → Publish" no longer match what you see.

1. Open <https://console.cloud.google.com/auth/audience?project=YOUR_PROJECT>
   (or: **Google Auth Platform** → **Audience** in the left sidebar)
2. Confirm the correct project is selected in the top bar
3. Under **Publishing status** you will see **Testing**
4. **If `Publish app` is greyed out**, the page says *"you must complete your configuration on the
   Branding page"* — go to **Branding** in the left sidebar and fill every field marked with `*`:
   App name, User support email, Developer contact information. Save.

   > **`Publish app` stays disabled even with a complete Branding page?** This is a widely reported
   > Google console trap (Oct 2026): the button does not enable from the app name + emails alone. It
   > needs **Application home page**, **Application privacy policy link** and a matching
   > **Authorised domain**. Fill those in (order matters — add the domain first, then the links):
   >
   > **One-time setup:** the repo is private, so GitHub file links 404 for anyone signed out — Google
   > cannot use them. The `site/` folder is published to GitHub Pages for exactly this reason.
   > Enable it once: **Settings → Pages → Source: GitHub Actions**.
   >
   > | Field | Value |
   > |---|---|
   > | Authorised domains → Add domain | `github.io` |
   > | Application home page | `https://deepakshinde231962-ctrl.github.io/automation/` |
   > | Application privacy policy link | `https://deepakshinde231962-ctrl.github.io/automation/privacy.html` |
   > | Application Terms of Service link | `https://deepakshinde231962-ctrl.github.io/automation/terms.html` |
   >
   > Anything already filled in stays. Then **Save** → back to **Audience** → `Publish app` is enabled.
   >
   > **DO NOT upload an App logo.** The Branding page states: *"After you upload a logo, you will need
   > to submit your app for verification"*. The logo is optional; uploading it turns a 2-minute publish
   > into a verification review. Leave it empty.
   >
   > **Leave these empty too:** Application home page, privacy policy link, Terms of Service link,
   > Authorised domains. They are optional and only matter for public verification.

   A greyed-out **Save** button means the values are already stored — nothing pending.
5. Come back to **Audience** → `Publish app` is now enabled → click it → **Confirm**
6. Publishing status becomes **In production**

> **Order matters:** publish the app *before* generating a new token. A token created while the app is
> still in Testing inherits the 7-day lifetime no matter when you create it.

What changes: refresh tokens stop expiring after 7 days.

### If the button stays disabled

| Symptom | Cause | Fix |
|---|---|---|
| `Publish app` greyed out | Unfinished Branding configuration | Fill App name / support email / developer contact on **Branding** |
| `Make internal` greyed out | App user type is **External** | Not needed — keep External |
| Asked for verification | `youtube.upload` is a sensitive scope | Skip it; unverified apps can still publish to your own channel

> **Do you need Google verification?** `youtube.upload` is a *sensitive* scope, so Google may show an
> "unverified app" warning and may ask for verification. You do **not** have to complete verification to
> keep publishing on your own channel — an unverified app just caps you at 100 users, which is irrelevant
> for a single-channel setup. Completing verification only removes the warning screen.

---

## Three ways to make the token permanent

| Option | Works free? | Effort | Token lifetime |
|---|---|---|---|
| **A. Make this repo public** → GitHub Pages | ✅ yes | 1 click + branding | Permanent |
| **B. Google Sites** (sites.google.com) | ✅ yes | ~10 min | Permanent |
| **C. Keep Testing** + refresh token every 7 days | ✅ yes | 2 min every week | 7 days |

> `Publish app` needs an **Application home page + privacy policy link on an Authorised domain**, and the
> domain must be one you can prove you own in **Search Console**. A third-party page (someone else's
> github.io / Google Sites) does NOT satisfy that. This is why the free "use any URL" advice fails.

### Option A — publish the site from this repo (recommended)

GitHub Pages on a **private** repo needs a paid plan. Making this repo public is free, but it exposes the
whole codebase and commit history — only do this if that is acceptable.

Then: **Settings → Pages → Source: GitHub Actions**, and use

```
Authorised domain : github.io
Home page         : https://deepakshinde231962-ctrl.github.io/automation/
Privacy policy    : https://deepakshinde231962-ctrl.github.io/automation/privacy.html
Terms of service  : https://deepakshinde231962-ctrl.github.io/automation/terms.html
```

### Option B — Google Sites (chosen — live now)

Site: <https://sites.google.com/view/deep-explains-automation>

Paste exactly this into **Branding** (add the domain first, then the three links, then Save):

```
Authorised domains -> Add domain : sites.google.com
Application home page            : https://sites.google.com/view/deep-explains-automation
Application privacy policy link  : https://sites.google.com/view/deep-explains-automation/privacy
Application Terms of Service link: https://sites.google.com/view/deep-explains-automation/terms
```

Then **Audience → Publish app → Confirm**. Publishing status becomes **In production**.

**Only after that**, generate a new token — a token created before publishing keeps the 7-day lifetime.

> Verified reachable from a GitHub Actions runner (`scripts/check_legal_urls.py`).

## Getting a working token right now

### 1. Get `client_secret.json`

<https://console.cloud.google.com/apis/credentials> → your **OAuth 2.0 Client ID** (Desktop app)
→ **Download JSON**

If you already have this file, reuse it — it is the same one stored in `YOUTUBE_CREDENTIALS_JSON`.

### 2. Generate a new token on a machine with a browser

```bash
pip install google-auth-oauthlib google-api-python-client
python3 scripts/generate_youtube_token.py client_secret_xxxxx.json
```

A browser opens:

1. Sign in with the account that owns **Deep Explains**
2. If you see *"Google hasn't verified this app"* → **Advanced** → **Go to … (unsafe)** (it is your own app)
3. Grant the requested access
4. The script writes `config/token.json`

### 3. Update the GitHub secret

<https://github.com/deepakshinde231962-ctrl/automation/settings/secrets/actions>

- **`YOUTUBE_TOKEN_JSON`** → paste the **entire** contents of `config/token.json`
- If you also keep **`REFRESH_TOKEN`**, put just the `refresh_token` value there

### 4. Verify

**Actions → "YouTube Auth Health" → Run workflow**

Expected: `OK: authorised as Deep Explains (… subs)`

### 5. Publish the waiting video

```bash
gh workflow run daily-content-factory.yml --ref main -f format=long -f auto_publish=true
```

The already-rendered **Atomic Habits** long will go out.

---

## What the automation now does about it

| Guard | Behaviour |
|---|---|
| `auth-health.yml` | Probes the token at 07:13 and 17:47 IST; opens one `[AUTH]` issue with these steps when it dies |
| Pre-render quota gate | Distinguishes a dead token from dead quota and fails in ~5 s instead of after a 12-minute render |
| `[PUBLISH FAILED]` issue | Posts the real traceback instead of a silent `failed` |
| `scripts/token_health_report.py` | Prints token health + the 7-day warning inside the `[AUTH]` issue |

## Rule of thumb

If a token is issued while the app is **still in Testing**, it dies 7 days later. Check that the consent
screen says **In production** before assuming any token is long-lived.
