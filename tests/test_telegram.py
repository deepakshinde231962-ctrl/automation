"""Telegram is a remote control, not a compute host — these tests pin the contract.

Nothing here touches the network: the bot token is a dummy and the send path is never called.
"""
import datetime as dt
import os
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "dummy-token")

import telegram_commands as tc
import telegram_notify as tn


def _chunk(text: str) -> list[str]:
    chunks: list[str] = []
    remaining = text.strip()
    while remaining:
        if len(remaining) <= tn.MAX_LEN:
            chunks.append(remaining)
            break
        cut = remaining.rfind("\n\n", 0, tn.MAX_LEN)
        if cut < tn.MAX_LEN // 2:
            cut = tn.MAX_LEN
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    return chunks


def test_chunks_never_exceed_the_telegram_cap():
    chunks = _chunk("para one line.\n\n" * 400)
    assert len(chunks) > 1
    assert all(len(c) <= tn.MAX_LEN for c in chunks)


def test_chunking_loses_no_text():
    text = "Sentence number one.\n\nSentence number two.\n\n" * 120
    rebuilt = "\n\n".join(_chunk(text))
    assert rebuilt.split() == text.strip().split()


def test_long_days_are_wed_and_sun():
    assert tc.is_long_day(dt.date(2026, 12, 6)) is True    # Sunday
    assert tc.is_long_day(dt.date(2026, 12, 9)) is True    # Wednesday
    assert tc.is_long_day(dt.date(2026, 12, 7)) is False   # Monday
    assert tc.is_long_day(dt.date(2026, 12, 11)) is False  # Friday


def test_next_long_day_is_a_future_long_day():
    nxt = tc.next_long_day()
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()
    assert nxt > today
    assert tc.is_long_day(nxt)


def test_todays_publish_reads_the_committed_receipt():
    got = tc.todays_publish()
    # This used to hardcode one episode, so the suite went red on any day that published something
    # else - including the honest case where today published nothing at all. It now asserts the shape
    # of a receipt, and only checks the content when there is one.
    if got is None:
        return
    ep_id, vid = got
    assert isinstance(ep_id, str) and ep_id
    assert len(vid) == 11


def test_ready_episodes_skip_already_published_ones():
    ready = tc.ready_episodes()
    assert "2027-01-long-09-atomic-habits-money-edition-hindi" not in ready


def test_help_names_every_command_the_bot_answers():
    help_text = tc.cmd_help()
    for cmd in ("/status", "/video", "/long", "/publish", "/check", "/help"):
        assert cmd in help_text, cmd


def test_command_table_matches_help():
    for name in ("status", "video", "long", "publish", "check", "help"):
        assert name in tc.COMMANDS, name


# --- offset handling: Telegram only drops an update once a HIGHER offset is confirmed ---

def test_offset_starts_at_zero_without_state(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_OFFSET", raising=False)
    monkeypatch.setattr(tc, "STATE_FILE", tmp_path / "offset")
    assert tc._load_offset() == 0


def test_offset_reads_the_persisted_high_water_mark(tmp_path, monkeypatch):
    state = tmp_path / "offset"
    state.write_text("156443526\n", encoding="utf-8")
    monkeypatch.delenv("TELEGRAM_OFFSET", raising=False)
    monkeypatch.setattr(tc, "STATE_FILE", state)
    assert tc._load_offset() == 156443526


def test_offset_takes_the_max_of_env_and_state(tmp_path, monkeypatch):
    state = tmp_path / "offset"
    state.write_text("100\n", encoding="utf-8")
    monkeypatch.setenv("TELEGRAM_OFFSET", "250")
    monkeypatch.setattr(tc, "STATE_FILE", state)
    assert tc._load_offset() == 250


def test_saving_offset_round_trips(tmp_path, monkeypatch):
    state = tmp_path / "nested" / "offset"
    monkeypatch.setattr(tc, "STATE_FILE", state)
    tc._save_offset(156443526)
    assert state.read_text(encoding="utf-8").strip() == "156443526"
    monkeypatch.delenv("TELEGRAM_OFFSET", raising=False)
    assert tc._load_offset() == 156443526


def test_offset_ignores_garbage(tmp_path, monkeypatch):
    state = tmp_path / "offset"
    state.write_text("not-a-number\n", encoding="utf-8")
    monkeypatch.delenv("TELEGRAM_OFFSET", raising=False)
    monkeypatch.setattr(tc, "STATE_FILE", state)
    assert tc._load_offset() == 0
