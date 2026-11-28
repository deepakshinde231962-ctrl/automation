"""24-Hour Post-Publish Auto-Cleanup for GitHub Storage & Local Render Space.

Why this exists:
- GitHub Free gives limited Actions artifact storage (500 MB) and repository size.
- Rendered 1080p MP4s + WAV/MP3 stems should NEVER stay on GitHub after a video
  has been published to YouTube.
- Safety guarantee: NEVER deletes unposted drafts or videos published fewer than
  `retention_hours` (default: 24 hours / 1 day) ago.
- After 24 hours post-publish, deletes:
  1. Matching GitHub Actions artifacts (`episode-<episode_id>-*`) via GitHub API
  2. Matching GitHub Release heavy media assets (`.mp4`, `.wav`, `.mp3`, etc.)
  3. Local rendered output bundles (`output/<episode_id>/`) and any stray heavy
     media binaries inside `episodes/<episode_id>/`
- Always preserves tiny JSON history (`episode.json` & `<id>.published.json`) so
  channel audit logs, scripts, and YouTube URLs are never lost.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

from deep_explains.security import ROOT_DIR

HEAVY_MEDIA_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".webm",
    ".avi",
    ".wav",
    ".mp3",
    ".m4a",
    ".aac",
    ".flac",
    ".zip",
}

DEFAULT_APPROVALS_DIR = ROOT_DIR / "approvals"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "output"
DEFAULT_EPISODES_DIR = ROOT_DIR / "episodes"


def published_manifest_path(episode_id: str, approvals_dir: Path | None = None) -> Path:
    base = approvals_dir or DEFAULT_APPROVALS_DIR
    return base / f"{episode_id}.published.json"


def _parse_utc(ts: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def record_published_episode(
    episode_id: str,
    video_id: str,
    privacy_status: str = "private",
    retention_hours: float = 24.0,
    published_at_utc: dt.datetime | None = None,
    approvals_dir: Path | None = None,
    source: str = "youtube_api",
) -> Path:
    """Write a lightweight publish receipt scheduling auto-cleanup 24h after posting."""
    pub_time = (published_at_utc or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    cleanup_after = pub_time + dt.timedelta(hours=float(retention_hours))
    target = published_manifest_path(episode_id, approvals_dir=approvals_dir)
    target.parent.mkdir(parents=True, exist_ok=True)

    receipt = {
        "episode_id": episode_id,
        "youtube_video_id": video_id,
        "youtube_url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
        "privacy_status": privacy_status,
        "published_at_utc": pub_time.isoformat(),
        "retention_hours": float(retention_hours),
        "cleanup_after_utc": cleanup_after.isoformat(),
        "source": source,
        "cleaned_up": False,
        "cleaned_at_utc": None,
        "cleanup_summary": None,
    }
    target.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def _default_github_request(
    method: str,
    url: str,
    token: str,
) -> tuple[int, Any]:
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "deep-explains-studio-cleanup/1.0",
    }
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            body = json.loads(raw.decode("utf-8")) if raw else {}
            return resp.status, body
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, {"error": err_body}


def _artifact_matches_episode(artifact_name: str, episode_id: str) -> bool:
    name = artifact_name.lower()
    ep = episode_id.lower()
    return (
        name == ep
        or name.startswith(f"episode-{ep}-")
        or name == f"episode-{ep}"
        or name.startswith(f"rendered-{ep}-")
        or name == f"rendered-{ep}"
        or f"-{ep}-" in name
        or name.endswith(f"-{ep}")
    )


def _cleanup_github_artifacts_for_episode(
    github_repo: str,
    token: str,
    episode_id: str,
    dry_run: bool,
    request_fn: Callable[[str, str, str], tuple[int, Any]],
) -> dict[str, Any]:
    deleted_ids: list[int] = []
    deleted_names: list[str] = []
    bytes_freed = 0
    errors: list[str] = []

    page = 1
    while page <= 10:
        url = f"https://api.github.com/repos/{github_repo}/actions/artifacts?per_page=100&page={page}"
        status, data = request_fn("GET", url, token)
        if status != 200 or not isinstance(data, dict):
            errors.append(f"List artifacts failed (HTTP {status}): {data}")
            break

        artifacts = data.get("artifacts", [])
        if not artifacts:
            break

        for art in artifacts:
            art_name = str(art.get("name", ""))
            art_id = art.get("id")
            if art.get("expired"):
                continue
            if not _artifact_matches_episode(art_name, episode_id):
                continue

            size_bytes = int(art.get("size_in_bytes", 0) or 0)
            if dry_run:
                deleted_ids.append(int(art_id))
                deleted_names.append(art_name)
                bytes_freed += size_bytes
                continue

            del_url = f"https://api.github.com/repos/{github_repo}/actions/artifacts/{art_id}"
            del_status, del_body = request_fn("DELETE", del_url, token)
            if del_status in (200, 204):
                deleted_ids.append(int(art_id))
                deleted_names.append(art_name)
                bytes_freed += size_bytes
            else:
                errors.append(f"Delete artifact {art_id} ({art_name}) failed (HTTP {del_status}): {del_body}")

        if len(artifacts) < 100:
            break
        page += 1

    return {
        "deleted_count": len(deleted_ids),
        "deleted_ids": deleted_ids,
        "deleted_names": deleted_names,
        "bytes_freed": bytes_freed,
        "errors": errors,
    }


def _cleanup_github_release_assets_for_episode(
    github_repo: str,
    token: str,
    episode_id: str,
    dry_run: bool,
    request_fn: Callable[[str, str, str], tuple[int, Any]],
) -> dict[str, Any]:
    deleted_assets: list[str] = []
    bytes_freed = 0
    errors: list[str] = []

    url = f"https://api.github.com/repos/{github_repo}/releases?per_page=50"
    status, data = request_fn("GET", url, token)
    if status != 200 or not isinstance(data, list):
        if status != 404:
            errors.append(f"List releases failed (HTTP {status}): {data}")
        return {
            "deleted_count": 0,
            "deleted_assets": [],
            "bytes_freed": 0,
            "errors": errors,
        }

    ep_low = episode_id.lower()
    for rel in data:
        tag = str(rel.get("tag_name", "")).lower()
        rel_name = str(rel.get("name", "")).lower()
        if ep_low not in tag and ep_low not in rel_name:
            continue
        for asset in rel.get("assets", []):
            asset_name = str(asset.get("name", ""))
            ext = Path(asset_name).suffix.lower()
            if ext not in HEAVY_MEDIA_EXTENSIONS:
                continue
            asset_id = asset.get("id")
            size_bytes = int(asset.get("size", 0) or 0)
            if dry_run:
                deleted_assets.append(asset_name)
                bytes_freed += size_bytes
                continue
            del_url = f"https://api.github.com/repos/{github_repo}/releases/assets/{asset_id}"
            del_status, del_body = request_fn("DELETE", del_url, token)
            if del_status in (200, 204):
                deleted_assets.append(asset_name)
                bytes_freed += size_bytes
            else:
                errors.append(f"Delete release asset {asset_id} ({asset_name}) failed (HTTP {del_status}): {del_body}")

    return {
        "deleted_count": len(deleted_assets),
        "deleted_assets": deleted_assets,
        "bytes_freed": bytes_freed,
        "errors": errors,
    }


def _cleanup_local_media_for_episode(
    episode_id: str,
    output_dir: Path,
    episodes_dir: Path,
    dry_run: bool,
) -> dict[str, Any]:
    deleted_paths: list[str] = []
    bytes_freed = 0

    ep_out_dir = output_dir / episode_id
    if ep_out_dir.exists() and ep_out_dir.is_dir():
        for f in sorted(ep_out_dir.rglob("*")):
            if f.is_file():
                bytes_freed += f.stat().st_size
                deleted_paths.append(str(f))
        if not dry_run:
            shutil.rmtree(ep_out_dir)

    ep_src_dir = episodes_dir / episode_id
    if ep_src_dir.exists() and ep_src_dir.is_dir():
        for f in sorted(ep_src_dir.rglob("*")):
            if f.is_file() and f.suffix.lower() in HEAVY_MEDIA_EXTENSIONS:
                bytes_freed += f.stat().st_size
                deleted_paths.append(str(f))
                if not dry_run:
                    f.unlink()

    return {
        "deleted_count": len(deleted_paths),
        "deleted_paths": deleted_paths,
        "bytes_freed": bytes_freed,
    }


def cleanup_posted_episodes(
    retention_hours: float | None = None,
    dry_run: bool = False,
    now_utc: dt.datetime | None = None,
    episode_id_filter: str | None = None,
    github_repo: str | None = None,
    github_token: str | None = None,
    approvals_dir: Path | None = None,
    output_dir: Path | None = None,
    episodes_dir: Path | None = None,
    request_fn: Callable[[str, str, str], tuple[int, Any]] | None = None,
) -> dict[str, Any]:
    """Delete rendered video artifacts & heavy media >=24h after YouTube publish."""
    now = (now_utc or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    app_dir = approvals_dir or DEFAULT_APPROVALS_DIR
    out_dir = output_dir or DEFAULT_OUTPUT_DIR
    ep_dir = episodes_dir or DEFAULT_EPISODES_DIR
    req = request_fn or _default_github_request

    repo = github_repo or os.environ.get("GITHUB_REPOSITORY", "").strip()
    token = github_token if github_token is not None else os.environ.get("GITHUB_TOKEN", "").strip()
    github_api_enabled = bool(repo and token)

    processed: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    total_bytes_freed = 0

    if not app_dir.exists():
        return {
            "checked_at_utc": now.isoformat(),
            "dry_run": dry_run,
            "github_api_enabled": github_api_enabled,
            "cleaned_episodes": [],
            "skipped_episodes": [],
            "total_bytes_freed": 0,
            "total_mb_freed": 0.0,
        }

    for receipt_file in sorted(app_dir.glob("*.published.json")):
        try:
            receipt = json.loads(receipt_file.read_text(encoding="utf-8"))
        except Exception as exc:
            skipped.append({"file": receipt_file.name, "reason": f"invalid JSON: {exc}"})
            continue

        ep_id = str(receipt.get("episode_id", "")).strip()
        if not ep_id:
            continue
        if episode_id_filter and ep_id != episode_id_filter:
            continue

        if receipt.get("cleaned_up"):
            skipped.append({"episode_id": ep_id, "reason": "already_cleaned"})
            continue

        published_at_str = receipt.get("published_at_utc")
        if not published_at_str:
            skipped.append({"episode_id": ep_id, "reason": "missing_published_at_utc"})
            continue

        published_at = _parse_utc(published_at_str)
        effective_hours = (
            float(retention_hours)
            if retention_hours is not None
            else float(receipt.get("retention_hours", 24.0))
        )
        due_at = published_at + dt.timedelta(hours=effective_hours)

        if now < due_at:
            remaining_hrs = round((due_at - now).total_seconds() / 3600.0, 2)
            skipped.append(
                {
                    "episode_id": ep_id,
                    "reason": "retention_window_active",
                    "cleanup_after_utc": due_at.isoformat(),
                    "hours_remaining": remaining_hrs,
                }
            )
            continue

        local_res = _cleanup_local_media_for_episode(
            episode_id=ep_id,
            output_dir=out_dir,
            episodes_dir=ep_dir,
            dry_run=dry_run,
        )

        gh_artifacts_res = {
            "deleted_count": 0,
            "deleted_ids": [],
            "deleted_names": [],
            "bytes_freed": 0,
            "errors": [],
        }
        gh_releases_res = {
            "deleted_count": 0,
            "deleted_assets": [],
            "bytes_freed": 0,
            "errors": [],
        }

        if github_api_enabled:
            gh_artifacts_res = _cleanup_github_artifacts_for_episode(
                github_repo=repo,
                token=token,
                episode_id=ep_id,
                dry_run=dry_run,
                request_fn=req,
            )
            gh_releases_res = _cleanup_github_release_assets_for_episode(
                github_repo=repo,
                token=token,
                episode_id=ep_id,
                dry_run=dry_run,
                request_fn=req,
            )

        ep_bytes_freed = (
            local_res["bytes_freed"]
            + gh_artifacts_res["bytes_freed"]
            + gh_releases_res["bytes_freed"]
        )
        total_bytes_freed += ep_bytes_freed
        had_errors = bool(gh_artifacts_res["errors"] or gh_releases_res["errors"])

        summary = {
            "local_files_deleted": local_res["deleted_count"],
            "local_bytes_freed": local_res["bytes_freed"],
            "github_artifacts_deleted": gh_artifacts_res["deleted_count"],
            "github_artifact_names": gh_artifacts_res["deleted_names"],
            "github_artifact_bytes_freed": gh_artifacts_res["bytes_freed"],
            "github_release_assets_deleted": gh_releases_res["deleted_count"],
            "github_release_bytes_freed": gh_releases_res["bytes_freed"],
            "total_bytes_freed": ep_bytes_freed,
            "errors": gh_artifacts_res["errors"] + gh_releases_res["errors"],
        }

        if not dry_run and not had_errors:
            receipt["cleaned_up"] = True
            receipt["cleaned_at_utc"] = now.isoformat()
            receipt["cleanup_summary"] = summary
            receipt_file.write_text(
                json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )

        processed.append(
            {
                "episode_id": ep_id,
                "youtube_video_id": receipt.get("youtube_video_id"),
                "published_at_utc": receipt.get("published_at_utc"),
                "marked_cleaned": (not dry_run and not had_errors),
                "summary": summary,
            }
        )

    return {
        "checked_at_utc": now.isoformat(),
        "dry_run": dry_run,
        "github_api_enabled": github_api_enabled,
        "cleaned_episodes": processed,
        "skipped_episodes": skipped,
        "total_bytes_freed": total_bytes_freed,
        "total_mb_freed": round(total_bytes_freed / (1024 * 1024), 2),
    }
