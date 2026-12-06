# Privacy Policy — Deep Explains Automation ("YouTube Agent")

Last updated: 2026-12-06

## What this application is

`YouTube Agent` is a **private, single-user automation** for the YouTube channel
**Deep Explains (@DeepExplainsOfficial)**. It is operated by the channel owner and is not offered as a
service to the public. It has exactly one user: the channel owner.

## What data it accesses

The application uses Google OAuth to access the YouTube Data API v3 with these scopes:

- `https://www.googleapis.com/auth/youtube.upload` — to upload videos and set thumbnails
- `https://www.googleapis.com/auth/youtube` — to manage the channel's own video metadata,
  playlists and subscriptions

It reads and writes only the channel owner's own YouTube channel. It does not read any other user's data.

## What it stores

- **OAuth credentials** are stored as encrypted GitHub Actions secrets in a private repository.
  They are never committed to source control, never logged, and are deleted from the CI runner at the
  end of every job.
- **Video files** are generated and uploaded from the CI runner and deleted immediately afterwards.
  They are never stored permanently.
- The application does **not** collect, sell, share, or transfer any personal data to third parties.
- The application does **not** use Google user data for advertising, profiling, or training models.

## Data retention

No Google user data is retained beyond the OAuth token needed to operate the channel. Revoking access
at <https://myaccount.google.com/permissions> immediately disables the application.

## Contact

deepakshinde231962@gmail.com
