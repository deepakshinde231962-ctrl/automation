# Deep Explains — Hindi YouTube Automation Studio (`@DeepExplainsOfficial`)

Self-hosted, **100% free-first**, **approval-gated** Hindi YouTube video production & growth system built specifically for **Deep Explains** (`UCXZOHb0tH7LFTzpruj3i96w`), combining the strongest patterns from **HyperFrames**, **Cinematic Skill**, **OmniVoice / VoiceStudio**, **Herk Edit Kit**, **rea-video**, **yt-research**, **LEANN**, and **darkzOGx/youtube-automation-agent**.

---

## Core Safety Guarantees (Hard-Enforced in Code)

1. **No Unapproved YouTube Uploads:** `youtube_publisher.py` refuses to upload unless a cryptographic SHA-256 human approval manifest exists in `approvals/<episode_id>.approved.json` for that exact script version, and defaults to `--dry-run` + `privacyStatus="private"`.
2. **Zero Paid API Surprises:** Every paid provider (`elevenlabs`, `openai`, `openrouter`, `kling`) is **blocked by default** (`PaidProviderBlockedError`) with estimated INR/USD cost shown until explicitly enabled via `--allow-paid` / `ALLOW_PAID_APIS=true`.
3. **Zero Leaked Secrets:** `.gitignore` + `scripts/security_check.py` + GitHub Actions CI strictly block `client_secret*.json`, `credentials.json`, `token*.json`, and `.env` from ever being committed.

---

## Forensic Audit & Growth Plan Included

Read the full evidence-backed analysis of `@DeepExplainsOfficial` (all 13 public videos audited on **2026-11-28**):
- [`research/channel-audit-2026-11-28.json`](research/channel-audit-2026-11-28.json) — observed views, durations, competitor benchmarks & real TTS/script bugs caught (`"बवासीर"` in Ep 4, `"अगला दृश्य"` in Ep 8, and Hanuman Chalisa audience-graph mismatch).
- [`research/channel-revamp-strategy.md`](research/channel-revamp-strategy.md) — **Track A (Recommended: India Money Reality & Case Studies)** vs **Track B (Full Pivot: Hindi Mysteries & Science Docs)** + 30-day execution checklist.
- [`research/github-ecosystem-review.md`](research/github-ecosystem-review.md) — complete evaluation of all 13 GitHub repositories and how the best 6 plug together cleanly.

---

## Quick Start (Zero Mandatory Dependencies!)

Works immediately with **Python 3.10+ standard library**:

```bash
# 1. Verify secret hygiene & local setup
python3 scripts/security_check.py
PYTHONPATH=src python3 -m deep_explains doctor

# 2. Run Automated Hindi Script, Pronunciation & Hook QC
PYTHONPATH=src python3 -m deep_explains qc episodes/2026-11-short-01-credit-card-trap
PYTHONPATH=src python3 -m deep_explains qc episodes/2026-12-long-01-indian-middle-class-trap

# 3. Build HyperFrames HTML5 Animated Video Player, SVG Thumbnail, SRT/VTT & SEO Bundle
PYTHONPATH=src python3 -m deep_explains build episodes/2026-11-short-01-credit-card-trap

# 4. Launch Live Deep Explains Studio Web Console
PYTHONPATH=src python3 -m deep_explains dashboard --host 0.0.0.0 --port 8080
```

---

## Local MP4 Rendering, Natural Hindi Voice & Safe YouTube Publishing

### 1. Place Your Google Desktop OAuth JSON Locally (NEVER Commit!)
Follow [`config/README.md`](config/README.md):
```bash
cp .env.example .env
cp ~/Downloads/client_secret_YOUR_ID.apps.googleusercontent.com.json config/credentials.json
chmod 600 config/credentials.json
```

### 2. Install Free Local Voice + MP4 Render Tools (Optional)
```bash
pip install -r requirements.txt
bash scripts/bootstrap_ecosystem.sh core
npm install -g hyperframes
# Optional natural local Hindi TTS (GPU / Apple Silicon):
bash scripts/bootstrap_ecosystem.sh voicestudio
```

### 3. Human Approval → Dry-Run → Private Upload
```bash
# Approve ONE specific reviewed episode (private/unlisted only by default):
PYTHONPATH=src python3 -m deep_explains approve episodes/2026-11-short-01-credit-card-trap --by "Deepak"

# Safe dry-run check (never touches YouTube):
PYTHONPATH=src python3 -m deep_explains upload episodes/2026-11-short-01-credit-card-trap

# Live PRIVATE upload (only when you run --execute locally with your OAuth):
PYTHONPATH=src python3 -m deep_explains upload episodes/2026-11-short-01-credit-card-trap \
  --video output/2026-11-short-01-credit-card-trap/2026-11-short-01-credit-card-trap.mp4 \
  --privacy private --execute
```

### 4. Auto-Cleanup Posted Videos After 1 Day (Save GitHub Space)
- Rendered `.mp4`/`.mp3`/`.wav` files are already gitignored (never bloat Git history).
- Whenever a video is uploaded via `publish-approved.yml` (or recorded manually with `mark-posted`), a tiny publish receipt (`approvals/<episode_id>.published.json`) schedules automatic cleanup **24 hours (1 day)** later.
- `.github/workflows/cleanup-posted-videos.yml` runs automatically every 6 hours (once merged to `main`, or anytime manually via GitHub Actions) and deletes:
  1. Matching GitHub Actions video artifacts (`episode-<episode_id>-*`) via GitHub API
  2. Matching GitHub Release heavy media assets (`.mp4`, `.wav`, `.mp3`, `.zip`)
  3. Local rendered `output/<episode_id>/` bundles & stray media binaries
  - Preserves tiny `episode.json` & `.published.json` logs so scripts and YouTube links remain tracked.

```bash
# If you uploaded manually via YouTube Studio, start the 24h cleanup timer:
PYTHONPATH=src python3 -m deep_explains mark-posted episodes/2026-11-short-01-credit-card-trap --video-id YOUR_YT_ID

# Preview or run cleanup locally / via GitHub Actions:
PYTHONPATH=src python3 -m deep_explains cleanup-posted --dry-run
PYTHONPATH=src python3 -m deep_explains cleanup-posted --hours 24
```

### 5. Daily Autopilot + 1-Word `"post kro"` Publishing (Zero Copyright Risk!)
Everything runs 24×7 on **GitHub Actions (Free Tier)** once merged to `main`:
1. **Every Morning at 09:00 IST (`.github/workflows/daily-content-factory.yml`):**
   - Picks the next fresh India Personal Finance topic (Shorts Mon/Tue/Thu/Fri/Sat + 10+ min Long-Form Wed/Sun from `episodes/daily-topic-bank.json` — **73 days of unique, 100/100 QC content pre-loaded: 60 Shorts + 13 Long-Form!**).
   - Generates full Title, A/B Title Variants, SEO Description + Chapters + Educational Disclaimer, Tags, Pinned Comment, 1280×720 PNG Thumbnail, Hindi SRT Captions & Broadcast MP4.
   - Runs **Copyright & YPP Originality Shield** (`copyright_guard.py`) — verifies 100% original procedural music/SFX, OFL Hind fonts, original SVG motion graphics, zero external clips/lyrics, and `<45%` cross-episode overlap.
   - Opens a GitHub Issue **`[READY] <Title>`** for your review — **NEVER uploads without your approval.**
2. **You Simply Comment `post kro` (`.github/workflows/post-kro-trigger.yml`):**
   - **Owner-Only Security:** Only repository owner comments are accepted.
   - Comment **`post kro`** (Public), **`post private`** (Private), **`post unlisted`** (Unlisted), or **`skip`** (deletes preview artifact immediately).
   - Automatically approves (SHA-256 manifest), uploads MP4 + Title + Description + Tags + Custom Thumbnail to YouTube, replies with the live YouTube link + Pinned Comment, and schedules **24-hour GitHub space auto-cleanup**!

---

## Run Automated Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```
