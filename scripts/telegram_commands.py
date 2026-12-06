#!/usr/bin/env python3
"""Answer the owner's Telegram commands by reading channel state and dispatching workflows.

Telegram stays a thin remote control: every command below resolves to a GitHub Actions run or a
live YouTube API read, so nothing depends on a laptop being awake.

Commands the owner can send to the bot:
    /status    aaj ka publish + token + open alerts
    /video     aaj ke video ka link
    /long      next Long day aur ready episode
    /publish   factory turant chalao (episode ready ho to)
    /check     token-check chalao
    /help      command list
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from telegram_notify import save_chat_id  # noqa: E402  (same folder, no package)

ROOT = pathlib.Path(__file__).resolve().parents[1]
API = "https://api.telegram.org/bot{token}/{method}"


# ---------------------------------------------------------------- telegram IO

def _token() -> str:
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set")
    return token


def _post(method: str, payload: dict) -> dict:
    req = urllib.request.Request(
        API.format(token=_token(), method=method),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read())


def reply(chat_id: str, text: str) -> None:
    _post("sendMessage", {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True})


# ---------------------------------------------------------------- channel state

def _ist_now() -> dt.datetime:
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))


def todays_publish() -> tuple[str, str] | None:
    """(episode_id, video_id) published today in IST, from the committed receipts."""
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    today = _ist_now().date().isoformat()
    for path in sorted((ROOT / "approvals").glob("*.published.json")):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
            ts = str(rec.get("published_at_utc") or "").strip()
            if not ts:
                continue
            when = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(ist)
            if when.date().isoformat() == today:
                return str(rec.get("episode_id")), str(rec.get("youtube_video_id") or "")
        except Exception:
            continue
    return None


def is_long_day(day: dt.date) -> bool:
    return day.weekday() == 6 or day.weekday() == 2  # Sun / Wed


def next_long_day() -> dt.date:
    day = _ist_now().date()
    for step in range(1, 8):
        candidate = day + dt.timedelta(days=step)
        if is_long_day(candidate):
            return candidate
    return day


def ready_episodes() -> list[str]:
    """Episode folders that exist but have no publish receipt yet."""
    published = {
        p.name[: -len(".published.json")]
        for p in (ROOT / "approvals").glob("*.published.json")
    }
    ready = []
    for folder in sorted((ROOT / "episodes").glob("*/")):
        if not (folder / "episode.json").exists():
            continue
        if folder.name not in published:
            ready.append(folder.name)
    return ready


def _gh(args: list[str]) -> str:
    proc = subprocess.run(["gh", *args], capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip()[:200])
    return proc.stdout.strip()


def _dispatch(workflow: str, fields: dict[str, str] | None = None) -> str:
    cmd = ["workflow", "run", workflow, "--ref", "main"]
    for key, value in (fields or {}).items():
        cmd += ["-f", f"{key}={value}"]
    _gh(cmd)
    return f"dispatched {workflow}"


# ---------------------------------------------------------------- commands

def cmd_status() -> str:
    now = _ist_now()
    lines = [f"📊 {now:%d %b %Y, %H:%M} IST ({now:%A})"]
    lines.append(f"Format: {'LONG' if is_long_day(now.date()) else 'SHORT'} day")

    found = todays_publish()
    if found:
        ep_id, vid = found
        lines.append(f"\n✅ Aaj publish hua:\nhttps://www.youtube.com/watch?v={vid}\n{ep_id}")
    else:
        lines.append("\n❌ Aaj abhi tak kuch publish nahi hua")
        nxt = next_long_day()
        if is_long_day(now.date()):
            lines.append(f"⚠️ Aaj LONG day hai — publish miss ho raha hai!")

    ready = ready_episodes()
    longs = [e for e in ready if "long" in e]
    lines.append(f"\n📦 Ready: {len(ready)} episodes ({len(longs)} Long)")
    lines.append(f"📅 Next Long day: {next_long_day():%a %d %b}")

    try:
        issues = json.loads(_gh(["issue", "list", "--state", "open", "--limit", "50", "--json", "number,title"]))
        alerts = [
            i for i in issues
            if any(k in i["title"] for k in ("TOKEN", "WATCHDOG", "PUBLISH FAILED", "AUTH", "ALERT"))
        ]
        lines.append(f"\n🚨 Alerts: {len(alerts)}")
        for a in alerts[:5]:
            lines.append(f"  #{a['number']} {a['title'][:52]}")
    except Exception as exc:
        lines.append(f"\n(alerts check failed: {str(exc)[:60]})")

    return "\n".join(lines)


def cmd_video() -> str:
    found = todays_publish()
    if not found:
        return "❌ Aaj koi video publish nahi hua abhi."
    ep_id, vid = found
    return f"🎬 Aaj ka video\nhttps://www.youtube.com/watch?v={vid}\n\n`{ep_id}`"


def cmd_long() -> str:
    nxt = next_long_day()
    ready = [e for e in ready_episodes() if "long" in e]
    lines = [f"📅 Next Long day: {nxt:%A %d %b %Y}", ""]
    if ready:
        lines.append(f"✅ Ready Long: {len(ready)}")
        for ep in ready[:4]:
            lines.append(f"  • {ep}")
    else:
        lines.append("⚠️ Koi ready Long episode nahi — factory ko naya banana padega")
    return "\n".join(lines)


def cmd_publish() -> str:
    ready = ready_episodes()
    longs = [e for e in ready if "long" in e]
    want_long = is_long_day(_ist_now().date())
    pick = (longs or ready)[0] if (longs or ready) else ""
    if not pick:
        return "⚠️ Koi ready episode nahi mila."
    fmt = "long" if "long" in pick else "short"
    url = f"https://github.com/{os.environ.get('REPO', 'deepakshinde231962-ctrl/automation')}/actions"
    msg = _dispatch(
        "daily-content-factory.yml",
        {"format": fmt, "episode_dir": f"episodes/{pick}", "auto_publish": "true", "privacy": "public"},
    )
    return f"🚀 {msg}\n\n`{pick}`\n\nProgress: {url}"


def cmd_check() -> str:
    return f"🔍 {_dispatch('token-check.yml')}\n\nVerdict issue me aayega."


def cmd_help() -> str:
    return (
        "🤖 Deep Explains bot\n\n"
        "/status  — aaj ka publish, alerts, ready episodes\n"
        "/video   — aaj ke video ka link\n"
        "/long    — next Long day + ready Long episodes\n"
        "/publish — factory turant chalao\n"
        "/check   — token check\n"
        "/help    — ye list"
    )


COMMANDS = {
    "status": cmd_status,
    "video": cmd_video,
    "long": cmd_long,
    "publish": cmd_publish,
    "check": cmd_check,
    "help": cmd_help,
    "start": cmd_help,
}


STATE_FILE = ROOT / ".telegram" / "offset"


def _load_offset() -> int:
    """Highest confirmed update_id. Telegram only drops an update once a HIGHER offset is sent,
    so the previous run's high-water mark is persisted instead of restarting at 0 every time."""
    candidates = []
    env = (os.environ.get("TELEGRAM_OFFSET") or "").strip()
    if env.isdigit():
        candidates.append(int(env))
    try:
        raw = STATE_FILE.read_text(encoding="utf-8").strip()
        if raw.isdigit():
            candidates.append(int(raw))
    except Exception:
        pass
    return max(candidates) if candidates else 0


def _save_offset(update_id: int) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(str(update_id) + "\n", encoding="utf-8")
    except Exception:
        pass


def main() -> int:
    """Handle the newest pending message from the owner."""
    token = _token()
    offset = _load_offset()
    req = urllib.request.Request(
        API.format(token=token, method="getUpdates"),
        data=json.dumps({"offset": offset, "timeout": 0}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        updates = json.loads(resp.read()).get("result", [])

    allowed = (os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    handled = 0
    registered = False
    for update in updates:
        msg = update.get("message") or {}
        chat = (msg.get("chat") or {}).get("id")
        text = (msg.get("text") or "").strip()
        if chat is None:
            continue
        if not text.startswith("/"):
            # A plain message is not a command, but it still has to be confirmed or the poller
            # re-reads it forever and never reaches the commands queued behind it.
            if str(chat) == (allowed or str(chat)):
                _save_offset(int(update.get("update_id", 0)) + 1)
            continue

        # First contact: the owner sent /start. Adopt this chat as the notification target so the
        # TELEGRAM_CHAT_ID secret is optional — one secret is enough to bring the bot up.
        if not allowed and not registered:
            save_chat_id(str(chat))
            registered = True
            reply(str(chat), "✅ Chat register ho gaya.\n\nAb /status, /video, /publish try karein.\n\n/help se poori list.")
            handled += 1
            # Confirm the update, otherwise Telegram hands it back on every single poll.
            _save_offset(int(update.get("update_id", 0)) + 1)
            continue
        if allowed and str(chat) != allowed:
            # Advance past it so a stranger's message can never block the owner's queue.
            _save_offset(int(update.get("update_id", 0)) + 1)
            continue  # only the owner drives the channel
        name = text.split()[0].lstrip("/").split("@")[0].lower()
        handler = COMMANDS.get(name)
        try:
            out = handler() if handler else f"❓ Samajh nahi aaya: {name}\n\n{cmd_help()}"
        except Exception as exc:
            out = f"⚠️ {name} fail hua: {str(exc)[:200]}"
        reply(str(chat), out)
        handled += 1
        print(f"handled {name} for {chat}")
        _save_offset(int(update.get("update_id", 0)) + 1)

    print(f"{handled} command(s) handled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
