#!/usr/bin/env python3
"""Advance-schedule upcoming days on YouTube (scheduled publish, 09:30 IST slot).

Why a rolling top-up instead of one giant run: YouTube Data API quota is
10,000 units/day per project and one upload costs 1,600 units, so at most ~5
videos can be scheduled per day. This script schedules the earliest uncovered
dates until the horizon is reached, max_items is hit, or quota runs out
(graceful stop — committed progress is kept and the next run resumes).

Receipt semantics are deliberate: a scheduled video's receipt carries
published_at_utc = its scheduled slot (09:30 IST on its publish date).
The factory/watchdog "already published today" gates compare that DATE, so
on the publish day the daily chain correctly stands down, and receipt-based
selection never re-picks a scheduled episode (no duplicates).

Run by .github/workflows/schedule-ahead.yml (daily cron + manual dispatch).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
SLOT_TIME = dt.time(9, 30)


def fmt_for(day: dt.date) -> str:
    return "long" if day.weekday() in (2, 6) else "short"  # Wed / Sun = Long


def slot_for(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, SLOT_TIME, tzinfo=IST)


def covered_state() -> tuple[set[str], set[str]]:
    """(receipted episode ids, IST dates that already have a receipt)."""
    eps: set[str] = set()
    dates: set[str] = set()
    for p in sorted((ROOT / "approvals").glob("*.published.json")):
        try:
            rec = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        eps.add(str(rec.get("episode_id") or p.name[: -len(".published.json")]))
        ts = str(rec.get("published_at_utc") or "")
        try:
            dates.add(dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(IST).date().isoformat())
        except Exception:
            continue
    return eps, dates


def release_state() -> tuple[set[str], set[str]]:
    """(covered dates, destined episode ids) from prepared-<date> releases.

    Dates: every prepared tag's date is covered - its video publishes via the
    daily chain, so the scheduler must not book another episode that day.
    Episode ids: for tags dated >= today (IST), parse asset names
    '<slug>-<date>.zip'. Those episodes are already destined for their slot;
    selecting them for a DIFFERENT date double-publishes the same episode
    (2026-12-29 incident: long-16, prepared for Dec-30, got advance-scheduled
    again for Jan-03). Callers pass them as selection exclusions.
    Fail-open everywhere: no gh/token/network -> empty sets.
    """
    dates: set[str] = set()
    eps: set[str] = set()
    try:
        out = subprocess.run(
            ["gh", "release", "list", "--limit", "100", "--json", "tagName"],
            cwd=ROOT, capture_output=True, text=True, timeout=60, check=True,
        )
        tags = [str(item.get("tagName") or "") for item in json.loads(out.stdout or "[]")]
    except Exception as exc:  # noqa: BLE001 - fail open
        print(f"release check unavailable ({type(exc).__name__}) - prepared assets not treated as covered", flush=True)
        return dates, eps

    today_s = dt.datetime.now(IST).date().isoformat()
    for tag in tags:
        if not tag.startswith("prepared-"):
            continue
        d = tag[len("prepared-"):]
        try:
            dates.add(dt.date.fromisoformat(d).isoformat())
        except ValueError:
            continue
        if d < today_s:
            continue  # past prepared releases never publish again; don't blacklist their episodes
        try:
            out = subprocess.run(
                ["gh", "release", "view", tag, "--json", "assets"],
                cwd=ROOT, capture_output=True, text=True, timeout=60, check=True,
            )
            for asset in json.loads(out.stdout or "{}").get("assets", []):
                name = str(asset.get("name") or "")
                if name.endswith(".zip"):
                    stem = name[: -len(".zip")]
                    if stem.endswith(d) and len(stem) > len(d) + 1:
                        eps.add(stem[: -(len(d) + 1)])
        except Exception as exc:  # noqa: BLE001 - fail open per release
            print(f"release asset check failed for {tag} ({type(exc).__name__}) - continuing fail-open", flush=True)
    return dates, eps


def git_commit_push(msg: str) -> None:
    # Actions checkouts have no git identity configured - without this the
    # commit dies with exit 128 AFTER the upload, orphaning the scheduled
    # video (uploaded but no receipt). Set it explicitly, like the factory.
    subprocess.run(["git", "config", "user.name", "deep-explains-bot"], cwd=ROOT, check=False)
    subprocess.run(["git", "config", "user.email", "bot@users.noreply.github.com"], cwd=ROOT, check=False)
    subprocess.run(["git", "add", "episodes/", "approvals/"], cwd=ROOT, check=False)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
        return
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=ROOT, check=True)
    for _ in range(3):
        subprocess.run(["git", "pull", "--rebase", "-q", "origin", "main"], cwd=ROOT, check=False)
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=ROOT).returncode == 0:
            return
    raise RuntimeError("git push failed after retries")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from-date", required=True, help="First IST date to consider (YYYY-MM-DD)")
    ap.add_argument("--horizon-days", type=int, default=10, help="Schedule dates up to today+horizon")
    ap.add_argument("--max-items", type=int, default=4, help="Max uploads this run (quota! 1 upload = 1600 units)")
    args = ap.parse_args()

    from deep_explains.daily_factory import prepare_daily_episode, select_or_generate_next_episode
    from deep_explains.youtube_publisher import create_approval, upload_video

    start = dt.date.fromisoformat(args.from_date)
    today_ist = dt.datetime.now(IST).date()
    horizon_end = today_ist + dt.timedelta(days=args.horizon_days)
    done_eps, done_dates = covered_state()
    rel_dates, rel_eps = release_state()
    if rel_dates:
        print(f"prepared-release dates also covered: {sorted(rel_dates)}", flush=True)
        done_dates |= rel_dates
    if rel_eps:
        print(f"prepared-release episodes excluded from selection: {sorted(rel_eps)}", flush=True)
        done_eps |= rel_eps
    print(f"schedule-ahead: from={start} horizon_end={horizon_end} max_items={args.max_items}", flush=True)
    print(f"already receipted: {len(done_eps)} episodes, {len(done_dates)} dates covered", flush=True)

    live = None
    try:
        import channel_doctor_dupes as doc

        live = doc.all_uploads(doc.client())
        print(f"live videos fetched: {len(live)} (ghost check on)", flush=True)
    except BaseException as exc:  # noqa: BLE001 - fail open to receipt-based selection
        print(f"live fetch unavailable ({type(exc).__name__}) - receipt-based selection", flush=True)

    scheduled: list[dict] = []
    day = start
    while day <= horizon_end and len(scheduled) < args.max_items:
        if day.isoformat() in done_dates:
            day += dt.timedelta(days=1)
            continue
        fmt = fmt_for(day)
        try:
            ep_dir, generated = select_or_generate_next_episode(
                preferred_format=fmt, live_videos=live, exclude_episodes=done_eps
            )
        except RuntimeError as exc:
            print(f"{day} ({fmt}): bank exhausted for this format - {exc}", flush=True)
            break
        ep_id = ep_dir.name
        if ep_id in done_eps:
            print(f"{day} ({fmt}): {ep_id} already receipted - skipping (selection anomaly)", flush=True)
            day += dt.timedelta(days=1)
            continue
        print(f"[{len(scheduled) + 1}] {day} ({fmt}): preparing {ep_id} (generated={generated})", flush=True)

        res = prepare_daily_episode(
            episode_dir=ep_dir, preferred_format=fmt, tts_provider="auto", render_mp4=True, fps=24
        )
        mp4 = pathlib.Path(res["render"]["output_mp4"])
        create_approval(
            ep_dir / "episode.json",
            approved_by="bulk_schedule_ahead (owner-approved autopilot)",
            allow_public=True,
            notes=f"Scheduled publish {day.isoformat()} 09:30 IST via schedule-ahead.",
        )
        slot_ist = slot_for(day)
        publish_at = slot_ist.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            out = upload_video(
                ep_dir, video_file=mp4, privacy_status="private", dry_run=False, publish_at=publish_at
            )
        except Exception as exc:
            if "quota" in str(exc).lower():
                print(f"QUOTA exhausted at {ep_id} - stopping gracefully; next run resumes here", flush=True)
                break
            raise

        # upload_video writes a receipt dated NOW; rewrite it dated at the slot so the
        # daily gates stand down on the publish day (see module docstring).
        receipt_path = ROOT / "approvals" / f"{ep_id}.published.json"
        rec = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.exists() else {}
        video_id = str(out.get("video_id") or rec.get("youtube_video_id") or "")
        if not video_id:
            raise RuntimeError(f"upload returned no video id for {ep_id}: {out}")
        rec.update(
            {
                "episode_id": ep_id,
                "youtube_video_id": video_id,
                "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
                "privacy_status": "scheduled",
                "published_at_utc": slot_ist.isoformat(),
                "scheduled_upload": True,
                "uploaded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "source": "bulk_schedule_ahead",
            }
        )
        rec.setdefault("retention_hours", 24.0)
        rec.setdefault("cleaned_up", False)
        receipt_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        git_commit_push(f"chore: advance-scheduled {ep_id} for {day.isoformat()} 09:30 IST [skip ci]")
        scheduled.append({"date": day.isoformat(), "format": fmt, "episode_id": ep_id, "video_id": video_id, "publish_at": publish_at})
        print(f"    SCHEDULED {ep_id} -> {video_id} at {publish_at}", flush=True)

        out_dir = ROOT / "output" / ep_id
        if out_dir.exists():
            shutil.rmtree(out_dir, ignore_errors=True)
        done_eps.add(ep_id)
        done_dates.add(day.isoformat())
        day += dt.timedelta(days=1)

    print("SUMMARY " + json.dumps({"scheduled": scheduled, "count": len(scheduled)}), flush=True)
    return 0


def _report_failure(exc: BaseException) -> None:
    """Persist the traceback where it can be read (log zips keep EOF-ing).

    Mirrors prepare-tomorrow's [PREPARE FAIL] pattern: a GitHub issue with
    the traceback tail. Fail-open - reporting must never mask the real error.
    """
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    print(tb, flush=True)
    try:
        body = (
            "### schedule-ahead crashed\n\n"
            f"Args: `{' '.join(sys.argv[1:])}`\n\n"
            "```\n" + "\n".join(tb.splitlines()[-60:]) + "\n```\n"
        )
        body_path = pathlib.Path("/tmp/schedule_fail.md")
        body_path.write_text(body, encoding="utf-8")
        subprocess.run(
            ["gh", "issue", "create", "--title", "[SCHEDULE FAIL] advance-scheduling crashed",
             "--body-file", str(body_path)],
            cwd=ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
    except Exception:  # noqa: BLE001 - reporting is best-effort
        pass


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - report then fail visibly
        _report_failure(exc)
        raise SystemExit(1)
