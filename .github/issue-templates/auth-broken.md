### YouTube OAuth token is NOT working

**Every scheduled publish will fail until this is fixed.** The factory still renders the video, but the
upload step cannot authenticate, so nothing reaches the channel.

## Fix (one time, ~2 minutes)

1. Locally run: `python3 scripts/generate_youtube_token.py <client_secret.json>`
   (needs a browser on any machine; it writes `config/token.json`)
2. GitHub -> **Settings -> Secrets and variables -> Actions**
3. Update **`YOUTUBE_TOKEN_JSON`** with the new `config/token.json` contents
   (and **`REFRESH_TOKEN`** if you keep that separately)
4. Re-run the **"YouTube Auth Health"** workflow — it must print `OK: authorised as ...`
5. Then dispatch **Daily Content Factory** to publish the already-prepared episode
