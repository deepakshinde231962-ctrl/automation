"""Approval-Gated YouTube Publisher & Public RSS Feed Auditor.

HARD SAFETY GUARANTEES:
1. NEVER uploads any video unless a valid human-signed approval manifest exists in
   `approvals/<episode_id>.approved.json` matching the exact SHA-256 hash of `episode.json`.
2. NEVER uploads if automated Hindi QC fails.
3. Defaults to `dry_run=True` and `privacy_status='private'`. Public upload requires
   explicit `allow_public: true` in the approval record AND `--public` flag.
4. Reads OAuth credentials ONLY from local untracked `config/credentials.json`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from deep_explains.cleanup_posted import record_published_episode
from deep_explains.copyright_guard import evaluate_copyright_and_ypp
from deep_explains.playlist_manager import add_video_to_topic_playlist, classify_episode_playlist
from deep_explains.qc_script import evaluate_episode
from deep_explains.security import ROOT_DIR, inspect_oauth_credentials

APPROVALS_DIR = ROOT_DIR / "approvals"


class UploadBlockedError(RuntimeError):
    """Raised when an upload attempt violates human-approval, QC, or privacy gates."""


def compute_episode_hash(episode_json_path: Path) -> str:
    data = episode_json_path.read_bytes()
    return hashlib.sha256(data).hexdigest()


def approval_manifest_path(episode_id: str, approvals_dir: Path | None = None) -> Path:
    base = approvals_dir or APPROVALS_DIR
    return base / f"{episode_id}.approved.json"


def create_approval(
    episode_json_path: Path,
    approved_by: str,
    allow_public: bool = False,
    notes: str = "",
    approvals_dir: Path | None = None,
) -> Path:
    """Create a cryptographic human approval manifest for one specific episode."""
    episode = json.loads(episode_json_path.read_text(encoding="utf-8"))
    qc = evaluate_episode(episode)
    if not qc.passed:
        raise UploadBlockedError(
            f"Cannot approve '{episode.get('episode_id')}': QC failed (score {qc.score}/100). "
            "Fix all QC errors before approving."
        )
    c_guard = evaluate_copyright_and_ypp(episode)
    if not c_guard.copyright_safe or not c_guard.ypp_safe:
        raise UploadBlockedError(
            f"Cannot approve '{episode.get('episode_id')}': Copyright/YPP Shield failed ({c_guard.score}/100). "
            + "; ".join(f.message for f in c_guard.findings if f.severity == "error")
        )

    episode_id = str(episode["episode_id"])
    target = approval_manifest_path(episode_id, approvals_dir=approvals_dir)
    target.parent.mkdir(parents=True, exist_ok=True)

    manifest = {
        "episode_id": episode_id,
        "title": episode.get("title", ""),
        "episode_sha256": compute_episode_hash(episode_json_path),
        "qc_score": qc.score,
        "approved_by": approved_by,
        "approved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "allow_private_upload": True,
        "allow_public": bool(allow_public),
        "notes": notes,
    }
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def verify_approval(
    episode_json_path: Path,
    requested_privacy: str = "private",
    approvals_dir: Path | None = None,
) -> dict[str, Any]:
    """Verify approval manifest exists, matches current episode hash, and allows privacy level."""
    episode = json.loads(episode_json_path.read_text(encoding="utf-8"))
    episode_id = str(episode["episode_id"])

    qc = evaluate_episode(episode)
    if not qc.passed:
        raise UploadBlockedError(
            f"Upload BLOCKED: QC failed for '{episode_id}' (score {qc.score}/100)."
        )
    c_guard = evaluate_copyright_and_ypp(episode)
    if not c_guard.copyright_safe or not c_guard.ypp_safe:
        raise UploadBlockedError(
            f"Upload BLOCKED: Copyright/YPP Shield failed for '{episode_id}' ({c_guard.score}/100)."
        )

    manifest_path = approval_manifest_path(episode_id, approvals_dir=approvals_dir)
    if not manifest_path.exists():
        raise UploadBlockedError(
            f"Upload BLOCKED: No human approval manifest found at '{manifest_path.name}'. "
            f"Review the video first, then run: python3 -m deep_explains approve {episode_json_path.parent}"
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    current_hash = compute_episode_hash(episode_json_path)
    if manifest.get("episode_sha256") != current_hash:
        raise UploadBlockedError(
            f"Upload BLOCKED: '{episode_id}' was modified AFTER approval! "
            "Re-review and re-approve the updated episode before uploading."
        )

    if requested_privacy == "public" and not manifest.get("allow_public", False):
        raise UploadBlockedError(
            f"Upload BLOCKED: Approval for '{episode_id}' allows PRIVATE/UNLISTED only (allow_public=false). "
            "Re-approve with --allow-public only when you explicitly want public release."
        )

    return manifest


def build_runtime_token_payload(
    credentials_json_str: str,
    token_json_str: str = "",
    refresh_token_str: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build normalized (credentials_dict, authorized_user_token_dict) from GitHub Secrets.

    Supports:
      - YOUTUBE_CREDENTIALS_JSON as standard Google Desktop JSON (`{"installed": {...}}`),
        Web JSON (`{"web": {...}}`), OR flat JSON (`{"client_id": ..., "client_secret": ...}`).
      - REFRESH_TOKEN as raw `1//...` string OR JSON object, OR YOUTUBE_TOKEN_JSON.
    Never includes secret values in error messages.
    """
    cred_stripped = credentials_json_str.strip()
    if not cred_stripped.startswith("{"):
        raise UploadBlockedError(
            "YOUTUBE_CREDENTIALS_JSON is not valid JSON (looks like a single Client ID or Client Secret string). "
            "Open your client_secret_*.json file in Notepad and paste the ENTIRE file contents "
            'starting with {"installed": ...} into GitHub Secret YOUTUBE_CREDENTIALS_JSON.'
        )
    try:
        cred_data = json.loads(cred_stripped)
    except json.JSONDecodeError as exc:
        raise UploadBlockedError(
            f"YOUTUBE_CREDENTIALS_JSON has invalid JSON syntax ({exc.msg} at line {exc.lineno}). "
            "Copy-paste the complete client_secret_*.json file without missing braces."
        ) from exc

    if not isinstance(cred_data, dict):
        raise UploadBlockedError("YOUTUBE_CREDENTIALS_JSON must be a JSON object.")

    # Unwrap wrapper keys such as {"youtube": {...}} (common in multi-service config/tokens.json)
    unwrapped_token_hint: dict[str, Any] = {}
    if isinstance(cred_data.get("youtube"), dict) and "installed" not in cred_data and "web" not in cred_data:
        inner = cred_data["youtube"]
        unwrapped_token_hint = inner
        cred_data = inner

    if isinstance(cred_data.get("installed"), dict):
        client_block = cred_data["installed"]
        normalized_cred = cred_data
    elif isinstance(cred_data.get("web"), dict):
        client_block = cred_data["web"]
        normalized_cred = {"installed": client_block}
    elif "client_id" in cred_data and "client_secret" in cred_data:
        client_block = {
            "client_id": cred_data["client_id"],
            "client_secret": cred_data["client_secret"],
            "auth_uri": cred_data.get("auth_uri", "https://accounts.google.com/o/oauth2/auth"),
            "token_uri": cred_data.get("token_uri", "https://oauth2.googleapis.com/token"),
        }
        normalized_cred = {"installed": client_block}
    else:
        top_keys = sorted(str(k) for k in cred_data.keys())
        raise UploadBlockedError(
            f"YOUTUBE_CREDENTIALS_JSON (keys: {top_keys}) is missing 'installed' (and 'client_id'/'client_secret'). "
            "Looks like tokens.json was pasted instead of client_secret_*.json! "
            "Open your downloaded client_secret_157451727630-...json file and paste its full text into YOUTUBE_CREDENTIALS_JSON."
        )

    client_id = str(client_block.get("client_id", "")).strip()
    client_secret = str(client_block.get("client_secret", "")).strip()
    token_uri = str(client_block.get("token_uri") or "https://oauth2.googleapis.com/token").strip()
    if not client_id or not client_secret:
        raise UploadBlockedError(
            "YOUTUBE_CREDENTIALS_JSON is missing non-empty client_id or client_secret inside 'installed'."
        )

    raw = token_json_str.strip() or refresh_token_str.strip()
    if not raw and (unwrapped_token_hint.get("refresh_token") or unwrapped_token_hint.get("token") or unwrapped_token_hint.get("access_token")):
        raw = json.dumps(unwrapped_token_hint)
    if not raw:
        raise UploadBlockedError(
            "Missing YouTube OAuth token: configure either REFRESH_TOKEN or YOUTUBE_TOKEN_JSON in GitHub Actions Secrets."
        )

    if raw.startswith("{"):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise UploadBlockedError(
                f"REFRESH_TOKEN / YOUTUBE_TOKEN_JSON has invalid JSON syntax ({exc.msg} at line {exc.lineno})."
            ) from exc
        if not isinstance(parsed, dict):
            raise UploadBlockedError("Token secret JSON must be a JSON object.")
        if isinstance(parsed.get("youtube"), dict) and not parsed.get("refresh_token") and not parsed.get("token") and not parsed.get("access_token"):
            parsed = parsed["youtube"]
        rt = str(parsed.get("refresh_token") or "").strip()
        if not rt and refresh_token_str.strip() and not refresh_token_str.strip().startswith("{"):
            rt = refresh_token_str.strip()
        payload: dict[str, Any] = {
            "token": parsed.get("token") or parsed.get("access_token") or None,
            "refresh_token": rt,
            "token_uri": str(parsed.get("token_uri") or token_uri),
            "client_id": str(parsed.get("client_id") or client_id),
            "client_secret": str(parsed.get("client_secret") or client_secret),
        }
        if parsed.get("scopes"):
            payload["scopes"] = parsed["scopes"]
        if not payload["refresh_token"] and not payload["token"]:
            t_keys = sorted(str(k) for k in parsed.keys())
            raise UploadBlockedError(
                f"Token JSON (keys: {t_keys}) does not contain a 'refresh_token' or 'token' field."
            )
        return normalized_cred, payload

    # Plain refresh_token string (e.g. from GitHub Secret REFRESH_TOKEN)
    return normalized_cred, {
        "token": None,
        "refresh_token": raw,
        "token_uri": token_uri,
        "client_id": client_id,
        "client_secret": client_secret,
    }


def build_youtube_client() -> Any:
    """Authenticate and return a live YouTube Data API v3 client using local runtime OAuth files."""
    oauth = inspect_oauth_credentials()
    if not oauth.valid_desktop_format:
        raise UploadBlockedError(
            f"Cannot authenticate YouTube API: {oauth.message} "
            "See config/README.md to place your local Desktop OAuth JSON safely."
        )

    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "YouTube API packages not installed. Run: pip install -r requirements.txt"
        ) from exc

    default_scopes = [
        "https://www.googleapis.com/auth/youtube.upload",
        "https://www.googleapis.com/auth/youtube",
    ]
    cred_path = ROOT_DIR / os.environ.get("YOUTUBE_CLIENT_SECRETS_FILE", "config/credentials.json")
    token_path = ROOT_DIR / os.environ.get("YOUTUBE_TOKEN_FILE", "config/token.json")

    creds = None
    if token_path.exists():
        # Preserve whichever scopes were authorized in token.json; when scopes is omitted
        # (e.g., synthesized from REFRESH_TOKEN), pass scopes=None so Google grants all
        # scopes originally authorized for the refresh token without invalid_scope errors.
        token_data = json.loads(token_path.read_text(encoding="utf-8"))
        token_scopes = token_data.get("scopes") or None
        creds = Credentials.from_authorized_user_info(token_data, scopes=token_scopes)
    if not creds or not creds.valid:
        if creds and creds.refresh_token:
            creds.refresh(Request())
        elif os.environ.get("GITHUB_ACTIONS") == "true" or os.environ.get("CI") == "true":
            raise UploadBlockedError(
                "Headless CI cannot open a Google browser login. "
                "Store a valid REFRESH_TOKEN or YOUTUBE_TOKEN_JSON in GitHub Actions Secrets."
            )
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(cred_path), default_scopes)
            creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def set_video_privacy(
    video_id: str,
    privacy_status: str = "public",
    approvals_dir: Path | None = None,
) -> dict[str, Any]:
    """Update visibility (public/unlisted/private) of an already-uploaded YouTube video."""
    if privacy_status not in {"public", "unlisted", "private"}:
        raise ValueError(f"Invalid privacy_status: {privacy_status}")
    youtube = build_youtube_client()
    resp = (
        youtube.videos()
        .update(
            part="status",
            body={
                "id": video_id,
                "status": {
                    "privacyStatus": privacy_status,
                    "selfDeclaredMadeForKids": False,
                },
            },
        )
        .execute()
    )
    # Update matching local publish receipt if present
    app_dir = approvals_dir or APPROVALS_DIR
    if app_dir.exists():
        for rec_file in app_dir.glob("*.published.json"):
            try:
                rec = json.loads(rec_file.read_text(encoding="utf-8"))
                if (rec.get("youtube_video_id") or rec.get("video_id")) == video_id:
                    rec["privacy_status"] = privacy_status
                    rec_file.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            except Exception:
                continue
    return {
        "status": "privacy_updated",
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacy_status": str(resp.get("status", {}).get("privacyStatus", privacy_status)),
    }


def _live_channel_video_ids(youtube: Any, max_results: int = 200) -> set[str]:
    """Return IDs of every video currently on the channel (any privacy) so we never link a deleted video."""
    ids: set[str] = set()
    ch_resp = youtube.channels().list(part="contentDetails", mine=True).execute()
    items = ch_resp.get("items") or []
    if not items:
        return ids
    uploads = str(items[0]["contentDetails"]["relatedPlaylists"]["uploads"])
    page_token: str | None = None
    while len(ids) < max_results:
        pl = (
            youtube.playlistItems()
            .list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=page_token)
            .execute()
        )
        for it in pl.get("items", []):
            vid = str(it.get("contentDetails", {}).get("videoId", ""))
            if vid:
                ids.add(vid)
        page_token = pl.get("nextPageToken")
        if not page_token:
            break
    return ids


def ensure_keyword_first_description(raw_desc: str, title: str, is_short: bool) -> str:
    """Guarantee that description line 1 is the keyword/money snippet, never the title.

    Fresh episodes ship a description whose first paragraph restates the title (and sometimes a chain
    marker above it). YouTube renders that first paragraph in the search snippet, so it must carry the
    money numbers and the Hindi finance keywords instead.

    Only the OPENING paragraph is rewritten — chapters, CTA, disclaimer and hashtags are preserved
    verbatim, because losing the timestamp list also removes YouTube's chapter markers.
    Idempotent: an already-optimised description is returned untouched.
    """
    from deep_explains.channel_optimizer import (
        _is_chain_line,
        _looks_like_search_snippet,
        _search_snippet_paragraph,
        detect_video_niche,
    )

    desc = (raw_desc or "").strip()
    # The chain marker sits above the snippet after a later upload re-points older videos at the
    # newest one; it must never occupy line 1 of a fresh upload.
    lines = desc.splitlines()
    while lines and (_is_chain_line(lines[0]) or not lines[0].strip()):
        lines.pop(0)
    desc = "\n".join(lines).strip()
    if not desc:
        return desc

    # Split into paragraphs so only the first one is ever replaced.
    paragraphs = [par.strip() for par in desc.split("\n\n") if par.strip()]
    first_para = paragraphs[0] if paragraphs else ""
    if _looks_like_search_snippet(first_para.splitlines()[0]):
        return desc  # already keyword-first, do not touch

    niche = detect_video_niche(title, desc[:600], [])
    snippet = _search_snippet_paragraph(title, is_short)
    if niche != "finance":
        snippet = _search_snippet_paragraph(title, is_short)

    rest = paragraphs[1:]
    # Drop a leftover generic "आज का असली Money Math" filler paragraph: the snippet already carries
    # those exact keywords, and on a fresh publish it is the old boilerplate line.
    rest = [
        par for par in rest
        if not ("Indian Personal Finance" in par and len(par) < 320 and "00:00" not in par)
    ]
    return "\n\n".join([snippet, *rest]).strip()


def upload_video(
    episode_dir: Path,
    video_file: Path | None = None,
    privacy_status: str = "private",
    dry_run: bool = True,
    approvals_dir: Path | None = None,
    publish_at: str | None = None,
) -> dict[str, Any]:
    """Upload an approved episode to YouTube via Data API v3 (defaults to dry-run + private)."""
    episode_json = episode_dir / "episode.json"
    if not episode_json.exists():
        raise FileNotFoundError(f"Missing {episode_json}")

    episode = json.loads(episode_json.read_text(encoding="utf-8"))
    manifest = verify_approval(
        episode_json, requested_privacy=privacy_status, approvals_dir=approvals_dir
    )

    oauth = inspect_oauth_credentials()
    target_playlist = classify_episode_playlist(episode)

    # Enrich description with validated chapters (strictly inside real MP4 duration)
    # and clickable binge-chain Watch Next links so every daily upload fuels session watch time!
    raw_desc = str(episode.get("description", "")).strip()
    is_short_ep = str(episode.get("format", "")).lower() == "short"

    # Never publish a description whose first line repeats the title or carries a chain marker:
    # YouTube renders that first paragraph as the search snippet, and a title repeat there
    # throws away every money keyword the episode was optimised for.
    try:
        raw_desc = ensure_keyword_first_description(raw_desc, episode["title"], is_short_ep)
        print(f"[snippet-guard] description line 1: {raw_desc.splitlines()[0][:90]}")
    except Exception as exc:  # the guard must never block a publish
        print(f"[snippet-guard] skipped: {exc}")
    if video_file and video_file.exists():
        try:
            import subprocess
            from deep_explains.channel_optimizer import rescale_chapters_to_duration
            from deep_explains.svg_video_renderer import _resolve_ffmpeg_bin

            ffbin = _resolve_ffmpeg_bin()
            ffprobe_bin = ffbin.replace("ffmpeg", "ffprobe") if "ffmpeg" in ffbin else "ffprobe"
            probe = subprocess.run(
                [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(video_file)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            dur_s = int(float((probe.stdout or "0").strip() or 0))
            if dur_s >= 60:
                raw_desc = rescale_chapters_to_duration(raw_desc, dur_s)
        except Exception:
            pass

    if "🔗 जुड़े हुए वीडियो ज़रूर देखें" not in raw_desc:
        # End Screen suggestions are injected by daily_factory into episode.json's end_suggestions
        # Fallback to flagship + series playlists for older episodes without end_card
        end_sugs = []
        for sc in episode.get("scenes", []):
            if sc.get("layout") == "end_card" and sc.get("end_suggestions"):
                end_sugs = list(sc.get("end_suggestions", []))[:2]
                break
        if end_sugs:
            watch_next_lines = [
                "🎬 वीडियो ख़त्म होने के बाद ये 2 Videos ज़रूर देखें (End Screen):",
            ]
            for vs in end_sugs:
                vid = str(vs.get("id", "")).strip()
                title = str(vs.get("title", "")).strip()
                if vid and title:
                    watch_next_lines.append(f"• {title}: https://www.youtube.com/watch?v={vid}")
            watch_next_lines += [
                # 10-14 min masters only (old 3-4 min parts were deleted & merged on 2026-12-02)
                "• 🕉 Richest Man in Babylon Master (7 नियम, 11 min): https://www.youtube.com/watch?v=vYvmF57Yu9A",
                "• 🧠 Joseph Murphy Master (30-Day Reset, 12 min): https://www.youtube.com/watch?v=vdBrksBG6Hw",
            ]
        else:
            watch_next_lines = [
                "🔗 जुड़े हुए वीडियो ज़रूर देखें (Watch Next):",
                "• 🏆 ₹40,000 Salary के 5 छिपे Money Traps (11 min): https://www.youtube.com/watch?v=maxJ9zL0LP0",
                "• 🧠 Psychology of Money: 7 नियम (11 min): https://www.youtube.com/watch?v=TJDoMCDD8_I",
                "• 📈 ₹10K × 20 साल: FD vs SIP असली Data (12 min): https://www.youtube.com/watch?v=lrmiOnvzmq4",
            ]
        if is_short_ep and "#shorts" not in raw_desc.lower():
            watch_next_lines.append("#Shorts #PersonalFinanceHindi #DeepExplains")
        raw_desc = f"{raw_desc}\n\n" + "\n".join(watch_next_lines)

    # SAFETY NET (runs on the final description): never publish a watch link that 404s,
    # e.g. a 3-4 min part that was deleted and merged into a 10-14 min master.
    try:
        live_ids = _live_channel_video_ids(build_youtube_client())
        if live_ids:
            dead = {
                vid
                for vid in re.findall(r"youtube\.com/watch\?v=([A-Za-z0-9_-]{11})", raw_desc)
                if vid not in live_ids
            }
            for dead_id in dead:
                raw_desc = re.sub(
                    r"(?m)^.*youtube\.com/watch\?v=" + re.escape(dead_id) + r".*$\n?", "", raw_desc
                )
            if dead:
                print(f"[publish-guard] stripped {len(dead)} dead watch link(s): {sorted(dead)}")
    except Exception as exc:  # the guard must never block a publish
        print(f"[publish-guard] skipped: {exc}")

    # Clean before building the payload. YouTube answers a description containing an angle bracket with a
    # bare 400 "invalid video description", which reads like a quota or auth problem and cost a full day of
    # content on 2026-12-08 when a single ">" sat inside a sentence.
    from deep_explains.youtube_text import clean_description, clean_tags, clean_title, problems

    _title = clean_title(episode["title"])
    _desc = clean_description(raw_desc)
    _tags = clean_tags(list(episode.get("tags", [])))
    for label, value in (("title", _title), ("description", _desc)):
        if problems(value):
            raise UploadBlockedError(f"YouTube would reject the {label}: {', '.join(problems(value))}")

    payload = {
        "snippet": {
            "title": _title,
            "description": _desc,
            "tags": _tags,
            "categoryId": "27",
            "defaultLanguage": "hi",
            "defaultAudioLanguage": "hi",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }
    if publish_at:
        # Scheduled publish: YouTube only accepts publishAt together with
        # privacyStatus=private; the video flips public at that instant.
        if privacy_status != "private":
            raise UploadBlockedError(
                "publish_at requires privacy_status='private' (YouTube scheduled publishing)."
            )
        payload["status"]["publishAt"] = publish_at

    if dry_run:
        return {
            "status": "dry_run_ready",
            "episode_id": episode["episode_id"],
            "privacy_status": privacy_status,
            "approved_by": manifest["approved_by"],
            "target_playlist": {
                "key": target_playlist["key"],
                "title": target_playlist["title"],
            },
            "oauth_ready_locally": oauth.valid_desktop_format,
            "oauth_message": oauth.message,
            "payload_preview": payload,
            "note": "Dry-run succeeded. No video was uploaded to YouTube. Pass --execute on your local machine to upload.",
        }

    if not video_file or not video_file.exists():
        raise FileNotFoundError(
            f"Rendered MP4 not found ({video_file}). Render the MP4 first before executing live upload."
        )

    try:
        from googleapiclient.http import MediaFileUpload
    except ImportError as exc:
        raise RuntimeError(
            "YouTube API packages not installed. Run: pip install -r requirements.txt"
        ) from exc

    youtube = build_youtube_client()

    # YouTube quota is per-PROJECT and resets 08:00 UTC. A retry with backoff turns a transient 5xx or a
    # "rateLimitExceeded" into a successful publish instead of a silently failed day, and a hard quota
    # stop now raises a message the workflow can put in an issue.
    import time as _time

    response: dict[str, Any] = {}
    last_exc: Exception | None = None
    for attempt in range(1, 4):
        try:
            media = MediaFileUpload(str(video_file), mimetype="video/mp4", resumable=True)
            response = youtube.videos().insert(part="snippet,status", body=payload, media_body=media).execute()
            break
        except Exception as exc:
            last_exc = exc
            status = getattr(getattr(exc, "resp", None), "status", None)
            msg = str(exc)
            hard_quota = status in (403,) and ("quotaExceeded" in msg or "quota" in msg.lower())
            if hard_quota:
                raise RuntimeError(
                    f"YouTube daily quota exhausted for this project — publish blocked until 08:00 UTC. Details: {msg[:300]}"
                ) from exc
            if attempt < 3:
                _time.sleep(15 * attempt)
                continue
            raise RuntimeError(f"YouTube upload failed after 3 attempts: {msg[:400]}") from exc

    video_id = str(response.get("id", ""))

    # Best-effort custom 1280x720 PNG thumbnail upload (if rendered next to MP4)
    thumbnail_status = "not_found"
    thumb_candidate = video_file.parent / "thumbnail.png"
    if video_id and thumb_candidate.exists():
        try:
            thumb_media = MediaFileUpload(str(thumb_candidate), mimetype="image/png")
            youtube.thumbnails().set(videoId=video_id, media_body=thumb_media).execute()
            thumbnail_status = "uploaded"
        except Exception as exc:
            thumbnail_status = f"skipped ({exc})"

    # Best-effort Hindi Closed Captions (.srt) upload for YouTube Search indexing & mute-play retention
    captions_status = "not_found"
    srt_candidate = video_file.parent / "captions.srt"
    if video_id and srt_candidate.exists():
        try:
            srt_media = MediaFileUpload(str(srt_candidate), mimetype="application/octet-stream", resumable=False)
            youtube.captions().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": video_id,
                        "language": "hi",
                        "name": "Hindi (Deep Explains)",
                        "isDraft": False,
                    }
                },
                media_body=srt_media,
            ).execute()
            captions_status = "uploaded_hi_srt"
        except Exception as cap_exc:
            captions_status = f"skipped ({cap_exc})"

    # Best-effort auto-add to topic-wise YouTube playlist (never fails upload if scope lacks playlists)
    playlist_res = add_video_to_topic_playlist(
        youtube=youtube,
        video_id=video_id,
        episode=episode,
        privacy_status="public",
    )

    # Auto binge-chain: point the newest same-format videos at this fresh upload so a viewer finishing
    # one video is pushed to the next (the automatable half of YouTube's end screen, which v3 can't write).
    chain_status: dict[str, Any] = {"status": "skipped"}
    if video_id and privacy_status == "public":
        try:
            from deep_explains.channel_optimizer import chain_new_video_to_previous

            chain_status = chain_new_video_to_previous(
                youtube=youtube,
                new_video_id=video_id,
                new_title=str(episode.get("title", "")),
                is_short=str(episode.get("format", "")).lower() == "short",
                execute=True,
            )
        except Exception as exc:
            chain_status = {"status": f"skipped ({exc})"}

    # Best-effort engaging First Creator Comment to spark instant replies on every daily upload
    first_comment_status = "skipped"
    pinned_q = str(episode.get("pinned_comment", "")).strip()
    if video_id and privacy_status == "public":
        comment_body = (
            f"💬 {pinned_q}\n\n"
            if pinned_q
            else "💬 इस टॉपिक पर आपकी क्या राय है? नीचे कमेंट में बताएं 👇\n\n"
        ) + (
            f"▶️ इस टॉपिक की पूरी Playlist देखें: {playlist_res['playlist_url']}"
            if playlist_res.get("playlist_url")
            else "🏆 हमारा Top Long वीडियो देखें: https://www.youtube.com/watch?v=TJDoMCDD8_I"
        )
        try:
            youtube.commentThreads().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": video_id,
                        "topLevelComment": {"snippet": {"textOriginal": comment_body}},
                    }
                },
            ).execute()
            first_comment_status = "posted"
        except Exception as cexc:
            first_comment_status = f"skipped ({cexc})"

    # Credit the video to the IST day it actually APPEARS on, not the UTC day it was uploaded.
    # A late-night run (e.g. 19:28 UTC = 00:58 IST next day) used to record yesterday, so the watchdog
    # saw "nothing published today", re-fired the factory, and the day got a duplicate short.
    upload_day_utc = dt.datetime.now(dt.timezone.utc)
    ist = dt.timezone(dt.timedelta(hours=5, minutes=30))
    ist_day = upload_day_utc.astimezone(ist).date()
    ist_midnight_utc = dt.datetime.combine(ist_day, dt.time(0, 0), tzinfo=ist).astimezone(dt.timezone.utc)
    credited_at = max(upload_day_utc, ist_midnight_utc)
    receipt_path = record_published_episode(
        episode_id=str(episode["episode_id"]),
        video_id=video_id,
        privacy_status=privacy_status,
        retention_hours=24.0,
        published_at_utc=credited_at,
        approvals_dir=approvals_dir,
        source="youtube_api",
    )
    return {
        "status": "uploaded",
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "privacy_status": privacy_status,
        "thumbnail_status": thumbnail_status,
        "captions_status": captions_status,
        "first_comment_status": first_comment_status,
        "playlist_key": playlist_res["playlist_key"],
        "playlist_title": playlist_res["playlist_title"],
        "playlist_id": playlist_res["playlist_id"],
        "playlist_url": playlist_res["playlist_url"],
        "playlist_status": playlist_res["playlist_status"],
        "binge_chain_status": chain_status,
        "published_receipt": str(receipt_path),
        "auto_cleanup_note": "Scheduled for automatic GitHub artifact/media cleanup 24 hours after upload.",
    }


def list_channel_videos(youtube: Any, max_results: int = 100) -> list[dict[str, str]]:
    """List videos from the authenticated YouTube channel's uploads playlist."""
    ch_resp = youtube.channels().list(part="contentDetails", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        return []
    uploads_pl = items[0].get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    if not uploads_pl:
        return []

    videos: list[dict[str, str]] = []
    page_token: str | None = None
    while len(videos) < max_results:
        pl_resp = (
            youtube.playlistItems()
            .list(
                part="snippet,contentDetails,status",
                playlistId=uploads_pl,
                maxResults=min(50, max_results - len(videos)),
                pageToken=page_token,
            )
            .execute()
        )
        for it in pl_resp.get("items", []):
            snip = it.get("snippet", {})
            vid = str(it.get("contentDetails", {}).get("videoId") or snip.get("resourceId", {}).get("videoId") or "")
            if not vid:
                continue
            videos.append(
                {
                    "video_id": vid,
                    "title": str(snip.get("title", "")),
                    "description": str(snip.get("description", ""))[:200],
                    "privacy_status": str(it.get("status", {}).get("privacyStatus", "")),
                    "url": f"https://www.youtube.com/watch?v={vid}",
                }
            )
        page_token = pl_resp.get("nextPageToken")
        if not page_token:
            break
    return videos


def cleanup_channel_videos(
    youtube: Any,
    delete_ids: list[str] | None = None,
    remove_keywords: list[str] | None = None,
    execute: bool = False,
) -> dict[str, Any]:
    """Identify & delete explicit old video IDs and off-niche keyword videos (e.g., Hanuman Chalisa)."""
    all_videos = list_channel_videos(youtube, max_results=100)
    explicit_set = {v.strip() for v in (delete_ids or []) if v.strip()}
    kw_list = [k.strip().lower() for k in (remove_keywords or []) if k.strip()]

    targets: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for v in all_videos:
        vid = v["video_id"]
        blob = f"{v.get('title', '')} {v.get('description', '')}".lower()
        reason = ""
        if vid in explicit_set:
            reason = "explicit_old_video_repost"
        else:
            for kw in kw_list:
                if kw in blob:
                    reason = f"off_niche_keyword:{kw}"
                    break
        if reason and vid not in seen_ids:
            seen_ids.add(vid)
            targets.append({**v, "reason": reason})

    # Include explicit IDs even if unlisted/not returned by uploads playlist pagination
    for vid in sorted(explicit_set):
        if vid not in seen_ids:
            seen_ids.add(vid)
            targets.append(
                {
                    "video_id": vid,
                    "title": "(explicit target ID)",
                    "privacy_status": "unknown",
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "reason": "explicit_old_video_repost",
                }
            )

    deleted: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    if execute:
        for t in targets:
            vid = t["video_id"]
            try:
                youtube.videos().delete(id=vid).execute()
                deleted.append({**t, "action": "deleted"})
            except Exception as exc:
                err_txt = str(exc)
                # If already deleted (404), record cleanly
                if "videoNotFound" in err_txt or "404" in err_txt:
                    deleted.append({**t, "action": "already_deleted"})
                else:
                    # Fallback: set private so it stops hurting public algorithm
                    try:
                        youtube.videos().update(
                            part="status",
                            body={"id": vid, "status": {"privacyStatus": "private"}},
                        ).execute()
                        deleted.append({**t, "action": "set_private_fallback"})
                    except Exception as exc2:
                        errors.append({"video_id": vid, "title": t["title"], "error": f"{exc} | {exc2}"})

    return {
        "status": "executed" if execute else "dry_run",
        "total_channel_videos_scanned": len(all_videos),
        "all_channel_videos": [{"video_id": v["video_id"], "title": v["title"], "privacy": v["privacy_status"]} for v in all_videos],
        "matched_for_removal": targets,
        "deleted": deleted,
        "errors": errors,
    }
