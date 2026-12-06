# OAuth app is now In production ✅

**Confirmed 2026-12-06** on project `euphoric-grin-516113-p2`:

```
Publishing status : In production
User type         : External
Authorised domain : google.com
Home page         : https://sites.google.com/view/deep-explains-automation
Privacy policy    : https://sites.google.com/view/deep-explains-automation/privacy
Terms of service  : https://sites.google.com/view/deep-explains-automation/terms
```

## What this fixes

While the app was in **Testing**, Google revoked the refresh token after **7 days**. That is why
publishes stopped on 2026-12-06 (token issued 2026-11-29, dead ~7 days later).

In **production** the refresh token does not expire until it is revoked.

## Important follow-up

The token currently stored in `YOUTUBE_TOKEN_JSON` was minted **while the app was still in Testing**,
so it may already be dead. **Generate one new token now** — that token inherits the production
lifetime and will not expire.

Steps: `docs/youtube-token-setup.md` → "Getting a working token right now".

## Regression notes

- Never click **Back to testing** on the Audience page — it restores the 7-day expiry.
- Do not upload an app logo: that triggers a branding verification review.
- `auth-health.yml` probes the token twice a day and opens an `[AUTH]` issue if it ever breaks.
