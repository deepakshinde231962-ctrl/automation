#!/usr/bin/env python3
"""Send a Telegram message from any workflow — the channel cockpit, not a compute host.

Telegram never renders or uploads anything. Every job stays on GitHub Actions; this module
only delivers the result to the owner's phone, so a publish, a dead token or a missed Long
reaches them without opening YouTube Studio.

Secrets:
    TELEGRAM_BOT_TOKEN  from @BotFather  (/newbot)
    TELEGRAM_CHAT_ID    from `python3 scripts/telegram_notify.py --discover`

Usage:
    python3 scripts/telegram_notify.py "video live ✅ https://youtu.be/xyz"
    python3 scripts/telegram_notify.py --file /tmp/report.md
    python3 scripts/telegram_notify.py --discover      # asks you to /start the bot, then prints the chat id
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LEN = 4000  # Telegram caps a message at 4096; leave room for the "(1/2)" counter

# The bot registers its own chat id on the first /start, so the owner only has to paste ONE secret.
# The committed file is the fallback whenever TELEGRAM_CHAT_ID is not configured.
CHAT_ID_FILE = pathlib.Path(__file__).resolve().parents[1] / ".telegram" / "chat_id"


def persisted_chat_id() -> str:
    """Chat id committed by the bot's first /start, or "" when it has not registered yet."""
    try:
        return CHAT_ID_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def save_chat_id(chat_id: str) -> None:
    CHAT_ID_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHAT_ID_FILE.write_text(str(chat_id).strip() + "\n", encoding="utf-8")


def _token() -> str:
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set")
    return token


def _call(token: str, method: str, payload: dict | None = None, timeout: int = 20) -> dict:
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(
        API.format(token=token, method=method),
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise SystemExit(f"Telegram API {method} failed: HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        # Never let a notification outage fail the publish job that called us.
        raise SystemExit(f"Telegram unreachable: {exc.reason}") from exc
    if not body.get("ok"):
        raise SystemExit(f"Telegram API {method} rejected: {body.get('description')}")
    return body


def discover_chat_id(token: str) -> str:
    """Poll getUpdates until the owner messages the bot, then return that chat id."""
    print("1. Telegram par apna naya bot kholiye")
    print("2. Usse /start bhejiye (ya koi bhi message)")
    print("3. Wait — 60 second tak dhoondhta hoon...\n")
    deadline = time.time() + 60
    seen_offset = 0
    while time.time() < deadline:
        body = _call(token, "getUpdates", {"offset": seen_offset, "timeout": 5})
        for update in body.get("result", []):
            seen_offset = max(seen_offset, int(update.get("update_id", 0)) + 1)
            msg = update.get("message") or update.get("channel_post") or {}
            chat = msg.get("chat") or {}
            if chat.get("id") is not None:
                who = chat.get("username") or chat.get("first_name") or chat.get("title") or "?"
                print(f"FOUND chat_id = {chat['id']}   ({who})")
                return str(chat["id"])
        time.sleep(2)
    raise SystemExit("Koi message nahi aaya. Bot ko /start bhejiye aur dobara chalaaiye.")


def send(token: str, chat_id: str, text: str, silent: bool = False) -> int:
    """Send `text`, splitting on paragraph boundaries. Returns the number of messages sent."""
    text = (text or "").strip()
    if not text:
        return 0

    chunks: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= MAX_LEN:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n\n", 0, MAX_LEN)
        if cut < MAX_LEN // 2:
            cut = remaining.rfind("\n", 0, MAX_LEN)
        if cut < MAX_LEN // 2:
            cut = MAX_LEN
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()

    for idx, chunk in enumerate(chunks, 1):
        label = f"({idx}/{len(chunks)})\n" if len(chunks) > 1 else ""
        _call(
            token,
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": label + chunk,
                "disable_web_page_preview": True,
                "disable_notification": silent,
            },
        )
    return len(chunks)


def main() -> int:
    ap = argparse.ArgumentParser(description="Send a Telegram message (GitHub Actions friendly).")
    ap.add_argument("text", nargs="?", default="", help="message text")
    ap.add_argument("--file", help="read the message from this file instead")
    ap.add_argument("--chat-id", default=os.environ.get("TELEGRAM_CHAT_ID", ""))
    ap.add_argument("--discover", action="store_true", help="find the chat id from recent messages")
    ap.add_argument("--silent", action="store_true", help="send without a notification sound")
    args = ap.parse_args()

    token = _token()

    if args.discover:
        chat_id = discover_chat_id(token)
        print(f"\nIsko GitHub secret TELEGRAM_CHAT_ID me daal dein: {chat_id}")
        send(token, chat_id, "✅ Deep Explains bot connected — channel updates yahin aayenge.")
        return 0

    chat_id = (args.chat_id or "").strip() or persisted_chat_id()
    if not chat_id:
        raise SystemExit("TELEGRAM_CHAT_ID is not set (run with --discover to find it)")

    text = args.text
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            text = fh.read()

    sent = send(token, chat_id, text, silent=args.silent)
    print(f"sent {sent} message(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
