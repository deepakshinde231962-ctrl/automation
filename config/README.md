# Secure Credentials & OAuth Setup (`config/`)

> **NEVER commit `credentials.json`, `client_secret_*.json`, `token.json`, or `.env` to Git!**
> This repository's `.gitignore` and CI (`scripts/security_check.py`) explicitly block them.

## 1. If a `client_secret_*.json` was ever shared in chat or uploaded anywhere

1. Open [Google Cloud Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials).
2. Click your OAuth 2.0 Client ID → **Reset Secret** (or delete the old client and create a fresh **Desktop app** OAuth 2.0 Client ID).
3. Download the fresh JSON directly to your own machine.

## 2. Enable Required Google APIs (Free Quota)

In Google Cloud Console for the same project:
- Enable **YouTube Data API v3** (10,000 free quota units/day; 1 upload ≈ 1,600 units).
- Enable **YouTube Analytics API** (for pulling real retention, CTR, and view velocity).
- Under **Google Auth Platform → Audience**, add the Google account that owns `@DeepExplainsOfficial` as a **Test User** (prevents `Error 403: access_denied`).

## 3. Place the File Locally (Untracked)

```bash
# On your local machine (NOT committed to Git):
cp ~/Downloads/client_secret_YOUR_ID.apps.googleusercontent.com.json config/credentials.json
chmod 600 config/credentials.json
```

## 4. Verify Safety Before Running Anything

```bash
python3 scripts/security_check.py
python3 -m deep_explains doctor
```

## 5. GitHub Repository Visibility Recommendation

- Consider switching `deepakshinde231962-ctrl/automation` from **Public** to **Private** in GitHub Settings if you plan to store channel analytics exports or private editorial roadmaps.
- If you later use GitHub Actions for scheduled checks, store secrets ONLY in **GitHub Settings → Secrets and variables → Actions** — never in files.
