# Telegram bot — the channel cockpit

Telegram is a **remote control, not a compute host**. Nothing renders on Telegram and nothing runs on a
laptop: every command resolves to a GitHub Actions run or a live YouTube API read.

## What it does

| Trigger | Message to the owner |
|---|---|
| Factory publishes a video | title, video link, playlist |
| Factory fails to publish | episode id, state, run link |
| `token-check` runs | `TOKEN OK` / `TOKEN DEAD` verdict |
| Watchdog finds a missed day | the day, plus the re-fire notice |
| Daily 12:00 IST | digest: today's publish, alerts, ready episodes |

Commands (send them to the bot):

```
/status    aaj ka publish + alerts + ready episodes
/video     aaj ke video ka link
/long      next Long day + ready Long episodes
/publish   factory turant chalao
/check     token check
/help      command list
```

## Setup (once, ~3 minutes)

1. Telegram par **@BotFather** kholiye → `/newbot` → naam aur username → token milega
   (`123456789:AAH...`).
2. Github → **Settings → Secrets and variables → Actions**:
   - `TELEGRAM_BOT_TOKEN` = wo token
3. Apne naye bot ko Telegram par kholiye aur **`/start`** bhejiye (zaroori — bot aapko tab hi
   message kar sakta hai).
4. Workflow **Telegram setup check** chalaiye (`telegram-setup-check.yml`). Wo:
   - token verify karta hai
   - aapka chat id dhoondh ke issue me print karta hai
5. Us chat id ko secret **`TELEGRAM_CHAT_ID`** me daaliye.
6. Setup check dobara chalaiye — "test message bhej diya" aana chahiye.

## Why polling instead of a webhook

GitHub Actions runners are ephemeral and cannot accept inbound webhooks. `telegram-bot.yml` therefore
calls `getUpdates` every 10 minutes. Telegram retains updates for 24 hours, so a 10-minute cadence has
a very wide margin; each poll grabs everything pending and answers only messages from
`TELEGRAM_CHAT_ID`, so a stranger who finds the bot cannot trigger a publish.

## Security notes

- The bot ignores commands from any chat other than `TELEGRAM_CHAT_ID`.
- No credentials are ever sent to Telegram; only video ids, titles and issue numbers.
- A Telegram outage can never block a publish: every notification step is `continue-on-error` and the
  sender exits non-zero only for its own call.
- The token lives in GitHub Secrets and is never written to the repository.

## Files

- `scripts/telegram_notify.py` — send a message (chunks long text on paragraph boundaries)
- `scripts/telegram_commands.py` — read the pending command, answer it, dispatch workflows
- `.github/workflows/telegram-bot.yml` — polls every 10 minutes
- `.github/workflows/telegram-digest.yml` — 12:00 IST daily digest
- `.github/workflows/telegram-setup-check.yml` — verifies the token and finds the chat id
- `tests/test_telegram.py` — chunking, Long-day maths, receipt reading, command table
