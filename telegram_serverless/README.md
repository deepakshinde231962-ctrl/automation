# Telegram Serverless bot (channel remote control)

Telegram Serverless runs backend JavaScript on **Telegram's own infrastructure** (V8 isolates + a
built-in SQLite database) — so this bot answers instantly, costs nothing to keep alive, and needs no
server.

It is a **remote control, not a compute host**: Telegram cannot run Python, ffmpeg or hold an MP4.
Every command here either dispatches a GitHub Actions workflow or reads channel state from the
repository, and replies with the result. Rendering and uploading stay on Actions.

## Architecture

```
Telegram  ──update──▶  tgcloud handler  ──fetch──▶  GitHub REST API
(your phone)          (Telegram's V8)                  │
                                                       ▼
                                              GitHub Actions
                                          (render + upload + verify)
```

| Command | What actually happens |
|---|---|
| `/status` | reads `approvals/*.published.json` + open alert issues + last factory run |
| `/video` | today's IST publish from the receipts |
| `/long` | Wed/Sun maths in IST, plus whether today's Long is live |
| `/publish` | `POST /actions/workflows/daily-content-factory.yml/dispatches` |
| `/check` | `POST .../token-check.yml/dispatches` |
| `/audit` | `POST .../audit-description-line1.yml/dispatches` |

## Why the GitHub token lives in the database

The runtime exposes **no environment variables** and no npm packages. A bot cannot read a secret from
its own config. So the owner sends the token once:

```
/token ghp_xxxxxxxx
```

`handlers/message.js` stores it in SQLite and **deletes the message** immediately. Nothing is echoed
back, and the token never reaches the repository.

The PAT needs: **Actions (read+write)**, **Contents (read)**, **Issues (read)**.

## Setup

1. **BotFather** → `/newbot` → save the API token.
2. **BotFather** → your bot → **Serverless** → turn it **on**.
3. **BotFather** → Serverless → **CLI Access** → copy the access token (`app<id>:<secret>`).
4. GitHub → **Settings → Secrets → Actions** → add **`TGCLOUD_TOKEN`** = that CLI token.
5. Run **Deploy Telegram Serverless bot** — it validates every module and pushes to Telegram.
6. Run it once with `migrate=true` to create the SQLite tables.
7. In Telegram, open the bot → send `/token ghp_...` → then `/help`.

No laptop, no `npx tgcloud login`, no local Node — the CLI runs from GitHub Actions with
`TGCLOUD_TOKEN` (the CLI checks that variable before local credentials).

## Deploy from the command line (alternative)

```bash
cd telegram_serverless
npx @tgcloud/cli login     # paste the CLI Access token
npx @tgcloud/cli push
npx @tgcloud/cli migrate
```

## Files

```
telegram_serverless/
├── tgcloud.jsonc              project config (linked by CLI login)
└── tgcloud/
    ├── schema.js              owner_state + command_log tables
    ├── handlers/
    │   ├── message.js         /command router + replay guard + secret redaction
    │   ├── callback_query.js  inline-button confirmations
    │   └── commands.js        BotFather command-menu update type
    └── lib/
        ├── config.js          repo slug, Long weekdays, workflow names
        ├── github.js          REST client (dispatch, file read, alerts, runs)
        ├── channel.js         IST maths + receipt reading + status text
        └── commands.js        the command table
```

## Rules that bite (learned from the SDK doc)

- The runtime is **not Node**: no `process`, no `fs`, no npm packages, no `Buffer`.
- Import project modules **with the `.js` extension**; import the SDK by name (`'sdk'`).
- Every DB call is async — always `await`.
- Handlers get the update **payload**, not the whole update; the full one is `ctx.update`.
- `.references()` / `foreignKey()` throw — this schema uses none.
