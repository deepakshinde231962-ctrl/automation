"""Unified CLI for Deep Explains YouTube Automation Studio."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from deep_explains.channel_optimizer import (
    apply_channel_growth_boost,
    audit_full_channel_niches_and_sync,
    link_connected_series_videos,
    optimize_channel_branding,
    optimize_old_channel_videos,
    run_channel_maintenance,
)
from deep_explains.cleanup_posted import cleanup_posted_episodes, record_published_episode
from deep_explains.subscriptions import unsubscribe_all_except
from deep_explains.copyright_guard import evaluate_copyright_and_ypp
from deep_explains.daily_factory import (
    extract_episode_id_from_issue_body,
    parse_post_command,
    prepare_daily_episode,
)
from deep_explains.dashboard import serve_dashboard
from deep_explains.playlist_manager import sync_all_topic_playlists
from deep_explains.qc_script import evaluate_episode
from deep_explains.render_video import detect_render_capabilities, render_episode_mp4
from deep_explains.security import ROOT_DIR, PaidProviderBlockedError, inspect_oauth_credentials
from deep_explains.storyboard_engine import build_episode_package
from deep_explains.tts_provider import synthesize_narration
from deep_explains.youtube_publisher import (
    UploadBlockedError,
    build_youtube_client,
    cleanup_channel_videos,
    create_approval,
    set_video_privacy,
    upload_video,
)


def _cmd_doctor(_args: argparse.Namespace) -> int:
    oauth = inspect_oauth_credentials()
    caps = detect_render_capabilities()
    payload = {
        "repo_root": str(ROOT_DIR),
        "safety_gates": {
            "human_approval_required_before_upload": True,
            "default_upload_privacy": "private",
            "paid_apis_blocked_without_permission": True,
        },
        "oauth_local_status": {
            "path": oauth.path,
            "exists": oauth.exists,
            "oauth_type": oauth.oauth_type,
            "valid_desktop_format": oauth.valid_desktop_format,
            "token_exists": oauth.token_exists,
            "message": oauth.message,
        },
        "render_capabilities": caps,
    }
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def _cmd_qc(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    ep_json = ep_dir / "episode.json" if ep_dir.is_dir() else ep_dir
    episode = json.loads(ep_json.read_text(encoding="utf-8"))
    report = evaluate_episode(episode)
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    return 0 if report.passed else 2


def _cmd_build(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    ep_json = ep_dir / "episode.json"
    episode = json.loads(ep_json.read_text(encoding="utf-8"))

    qc = evaluate_episode(episode)
    if not qc.passed and not args.force:
        print(
            f"BUILD BLOCKED: QC failed for '{episode['episode_id']}' (score {qc.score}/100). "
            "Fix errors first or pass --force for draft preview.",
            file=sys.stderr,
        )
        print(json.dumps(qc.to_dict(), indent=2, ensure_ascii=False), file=sys.stderr)
        return 2

    pkg = build_episode_package(ep_dir)
    build_dir = Path(pkg["build_dir"])

    try:
        if args.voiceover:
            audio_path = Path(args.voiceover)
            tts_info = {
                "provider": "external-voiceover",
                "status": "provided" if audio_path.exists() else "missing",
                "audio_path": str(audio_path) if audio_path.exists() else None,
                "pronunciation_fixes": [],
                "note": f"Using pre-synthesized Hindi voiceover: {audio_path}",
            }
        else:
            tts_res = synthesize_narration(
                episode=episode,
                output_dir=build_dir,
                provider=args.tts_provider,
                voice=getattr(args, "voice", None),
                allow_paid=args.allow_paid,
            )
            audio_path = Path(tts_res.audio_path) if tts_res.audio_path else None
            tts_info = {
                "provider": tts_res.provider,
                "voice": tts_res.voice,
                "status": tts_res.status,
                "audio_path": tts_res.audio_path,
                "scene_timing_path": tts_res.scene_timing_path,
                "pronunciation_fixes": tts_res.pronunciation_fixes,
                "note": tts_res.note,
            }
    except PaidProviderBlockedError as exc:
        print(str(exc), file=sys.stderr)
        return 3

    render_res = render_episode_mp4(
        episode=episode,
        build_dir=build_dir,
        audio_path=audio_path,
        render_mp4=args.render_mp4,
        fps=args.fps,
    )

    result = {
        "episode_id": episode["episode_id"],
        "build_dir": str(build_dir),
        "qc_score": qc.score,
        "qc_passed": qc.passed,
        "tts": tts_info,
        "render": {
            "status": render_res.status,
            "renderer_used": render_res.renderer_used,
            "output_mp4": render_res.output_mp4,
            "thumbnail_png": render_res.thumbnail_png,
            "player_html": render_res.player_html,
            "duration_seconds": render_res.duration_seconds,
            "size_bytes": render_res.size_bytes,
            "note": render_res.note,
        },
        "artifacts": pkg["artifacts"],
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def _cmd_new_episode(args: argparse.Namespace) -> int:
    slug = re.sub(r"[^a-z0-9\-]+", "-", args.slug.lower()).strip("-")
    if not slug:
        print("Invalid slug.", file=sys.stderr)
        return 1
    ep_dir = ROOT_DIR / "episodes" / slug
    ep_dir.mkdir(parents=True, exist_ok=True)
    ep_json = ep_dir / "episode.json"
    if ep_json.exists() and not args.overwrite:
        print(f"Episode already exists: {ep_json}", file=sys.stderr)
        return 1

    is_short = args.format == "short"
    template = {
        "episode_id": slug,
        "profile": args.profile,
        "format": args.format,
        "aspect_ratio": "9:16" if is_short else "16:9",
        "resolution": [1080, 1920] if is_short else [1920, 1080],
        "fps": 30,
        "language": "hi-IN",
        "title": args.title,
        "ab_title_variants": [args.title],
        "thumbnail": {
            "badge": "DEEP EXPLAINS",
            "headline": args.title[:22],
            "subheadline": "असली गणित समझो!",
            "metric_left": {"label": "BEFORE", "value": "₹0", "tone": "danger"},
            "metric_right": {"label": "AFTER", "value": "₹1L", "tone": "safe"},
        },
        "description": f"{args.title}\n\n⚠️ Disclaimer: यह वीडियो केवल शिक्षा और सामान्य जानकारी के लिए है, व्यक्तिगत वित्तीय सलाह नहीं।\n\n#DeepExplains #PersonalFinanceHindi",
        "tags": ["deep explains", "hindi explainer"],
        "pinned_comment": "इस विषय पर आपका अनुभव क्या रहा? कमेंट में बताएं!",
        "scenes": [
            {
                "id": "hook",
                "start": 0.0,
                "end": 12.0 if is_short else 120.0,
                "layout": "shock_hero",
                "badge": "HOOK",
                "headline": args.title[:30],
                "subtext": "पहले 3 सेकंड का शॉक फैक्ट यहाँ लिखें",
                "counter_from": 10000,
                "counter_to": 50000,
                "accent": "danger",
                "narration": "₹50,000 का यह सच 90% लोग नहीं जानते — चलिए 45 सेकंड में असली हिसाब देखते हैं!",
                "caption": "₹50,000 का यह सच 90% लोग नहीं जानते!",
            },
            {
                "id": "cta",
                "start": 12.0 if is_short else 120.0,
                "end": 45.0 if is_short else 540.0,
                "layout": "checklist_cta",
                "badge": "ACTION PLAN",
                "headline": "आज के 3 कदम",
                "items": ["1. पहला ठोस कदम", "2. दूसरा ठोस कदम", "3. तीसरा ठोस कदम"],
                "cta": "Deep Explains Subscribe करो 🔔",
                "accent": "gold",
                "narration": "ये 3 कदम आज ही लागू करें और ऐसे असली गणित के लिए Deep Explains को सब्सक्राइब करें!",
                "caption": "Deep Explains Subscribe करो 🔔",
            },
        ],
    }
    ep_json.write_text(json.dumps(template, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Created episode template: {ep_json}")
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    ep_json = ep_dir / "episode.json"
    try:
        manifest_path = create_approval(
            episode_json_path=ep_json,
            approved_by=args.by,
            allow_public=args.allow_public,
            notes=args.notes,
        )
    except UploadBlockedError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(f"Approved episode manifest saved: {manifest_path}")
    return 0


def _cmd_upload(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    privacy = "public" if args.public else args.privacy
    dry_run = not args.execute
    video_file = Path(args.video) if args.video else None
    try:
        res = upload_video(
            episode_dir=ep_dir,
            video_file=video_file,
            privacy_status=privacy,
            dry_run=dry_run,
        )
    except (UploadBlockedError, FileNotFoundError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_mark_posted(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    ep_json = ep_dir / "episode.json" if ep_dir.is_dir() else ep_dir
    if ep_json.exists():
        episode = json.loads(ep_json.read_text(encoding="utf-8"))
        ep_id = str(episode["episode_id"])
    else:
        ep_id = ep_dir.name

    receipt_path = record_published_episode(
        episode_id=ep_id,
        video_id=args.video_id,
        privacy_status=args.privacy,
        retention_hours=args.hours,
        source="manual_youtube_studio",
    )
    print(
        json.dumps(
            {
                "status": "marked_posted",
                "episode_id": ep_id,
                "youtube_video_id": args.video_id,
                "retention_hours": args.hours,
                "receipt": str(receipt_path),
                "note": f"GitHub video artifacts & local media for '{ep_id}' will auto-delete {args.hours}h after publish.",
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_cleanup_posted(args: argparse.Namespace) -> int:
    res = cleanup_posted_episodes(
        retention_hours=args.hours,
        dry_run=args.dry_run,
        episode_id_filter=args.episode_id,
        github_repo=args.github_repo,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_copyright_check(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir)
    ep_json = ep_dir / "episode.json" if ep_dir.is_dir() else ep_dir
    episode = json.loads(ep_json.read_text(encoding="utf-8"))
    report = evaluate_copyright_and_ypp(episode)
    print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    return 0 if (report.copyright_safe and report.ypp_safe) else 2


def _cmd_daily_prepare(args: argparse.Namespace) -> int:
    ep_dir = Path(args.episode_dir) if args.episode_dir else None
    pref_fmt = None if args.format == "auto" else args.format
    try:
        res = prepare_daily_episode(
            episode_dir=ep_dir,
            preferred_format=pref_fmt,
            tts_provider=args.tts_provider,
            render_mp4=args.render_mp4,
            fps=args.fps,
            mark_review_ready=not args.no_mark_queued,
            artifact_name=args.artifact_name,
            run_url=args.run_url,
        )
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_parse_comment(args: argparse.Namespace) -> int:
    cmd = parse_post_command(args.comment)
    ep_id = extract_episode_id_from_issue_body(args.issue_body) if args.issue_body else None
    print(json.dumps({"episode_id": ep_id, **cmd}, indent=2, ensure_ascii=False))
    return 0


def _cmd_sync_playlists(args: argparse.Namespace) -> int:
    try:
        youtube = build_youtube_client() if args.execute else None
        res = sync_all_topic_playlists(
            youtube=youtube,
            privacy_status=args.privacy,
            execute=args.execute,
        )
    except (UploadBlockedError, RuntimeError, Exception) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_set_privacy(args: argparse.Namespace) -> int:
    try:
        res = set_video_privacy(video_id=args.video_id, privacy_status=args.privacy)
    except (UploadBlockedError, ValueError, RuntimeError, Exception) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_channel_cleanup(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    delete_ids = [x.strip() for x in (args.delete_ids or "").split(",") if x.strip()]
    keywords = [x.strip() for x in (args.remove_keywords or "").split(",") if x.strip()]
    res = cleanup_channel_videos(
        youtube=youtube,
        delete_ids=delete_ids,
        remove_keywords=keywords,
        execute=args.execute,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_optimize_old_videos(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    skip_ids = {x.strip() for x in (args.skip_ids or "").split(",") if x.strip()}
    res = optimize_old_channel_videos(
        youtube=youtube,
        skip_video_ids=skip_ids,
        execute=args.execute,
        update_thumbnails=not args.no_thumbnails,
        assign_playlists=not args.no_playlists,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_optimize_channel(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = optimize_channel_branding(
        youtube=youtube,
        trailer_video_id=(args.trailer_id or None),
        banner_image_path=(args.banner or None),
        execute=args.execute,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_link_series(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = link_connected_series_videos(youtube=youtube, execute=args.execute)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_growth_boost(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = apply_channel_growth_boost(
        youtube=youtube,
        watermark_path=(args.watermark or None),
        execute=args.execute,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_full_audit(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = audit_full_channel_niches_and_sync(youtube=youtube, execute=args.execute)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_maintain(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = run_channel_maintenance(
        youtube=youtube,
        execute=args.execute,
        refresh_thumbnails=not args.no_thumbnails,
        post_comments=not args.no_comments,
        ensure_series_playlists=not args.no_series,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_unsubscribe(args: argparse.Namespace) -> int:
    youtube = build_youtube_client()
    res = unsubscribe_all_except(
        youtube=youtube,
        keep_titles=[k.strip() for k in (args.keep or "").split(",") if k.strip()],
        execute=args.execute,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


def _cmd_dashboard(args: argparse.Namespace) -> int:
    serve_dashboard(host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="deep-explains",
        description="Deep Explains (@DeepExplainsOfficial) — Self-Hosted Approval-Gated YouTube Automation Studio",
    )
    sub = p.add_subparsers(dest="command", required=True)

    sp_doc = sub.add_parser("doctor", help="Check security, OAuth format (redacted), and rendering tools")
    sp_doc.set_defaults(func=_cmd_doctor)

    sp_qc = sub.add_parser("qc", help="Run automated Hindi script, pronunciation, hook & title QC")
    sp_qc.add_argument("episode_dir", help="Path to episode folder or episode.json")
    sp_qc.set_defaults(func=_cmd_qc)

    sp_build = sub.add_parser("build", help="Build HyperFrames HTML storyboard, PNG/SVG thumbnail, SRT captions & MP4")
    sp_build.add_argument("episode_dir", help="Path to episode folder")
    sp_build.add_argument(
        "--tts-provider",
        default="dry-run",
        help="auto | omnivoice | voicestudio | google-chirp3 | edge-tts | dry-run",
    )
    sp_build.add_argument("--voice", default=None, help="Optional voice override (default: hi-IN-SwaraNeural female)")
    sp_build.add_argument("--voiceover", default=None, help="Path to existing Hindi voiceover MP3/WAV file")
    sp_build.add_argument("--render-mp4", action="store_true", help="Encode real broadcast H.264/AAC MP4")
    sp_build.add_argument("--fps", type=int, default=24, help="MP4 framerate (default: 24)")
    sp_build.add_argument("--allow-paid", action="store_true", help="Explicitly allow paid API providers")
    sp_build.add_argument("--force", action="store_true", help="Build draft even if QC reports errors")
    sp_build.set_defaults(func=_cmd_build)

    sp_new = sub.add_parser("new-episode", help="Scaffold a new Short or Long-Form episode template")
    sp_new.add_argument("slug", help="Episode folder slug (e.g., 2026-12-short-02-emi-trap)")
    sp_new.add_argument("--title", required=True, help="Standalone curiosity title (no Ep N!)")
    sp_new.add_argument("--format", choices=["short", "long"], default="short")
    sp_new.add_argument("--profile", default="deep-explains-finance")
    sp_new.add_argument("--overwrite", action="store_true")
    sp_new.set_defaults(func=_cmd_new_episode)

    sp_app = sub.add_parser("approve", help="Record explicit human approval for one specific episode")
    sp_app.add_argument("episode_dir", help="Path to episode folder")
    sp_app.add_argument("--by", required=True, help="Approver name (e.g., Deepak)")
    sp_app.add_argument("--allow-public", action="store_true", help="Explicitly allow public visibility")
    sp_app.add_argument("--notes", default="", help="Optional review notes")
    sp_app.set_defaults(func=_cmd_approve)

    sp_up = sub.add_parser("upload", help="Approval-gated YouTube uploader (dry-run & private by default)")
    sp_up.add_argument("episode_dir", help="Path to episode folder")
    sp_up.add_argument("--video", default=None, help="Path to rendered MP4 file")
    sp_up.add_argument("--privacy", choices=["private", "unlisted"], default="private")
    sp_up.add_argument("--public", action="store_true", help="Upload as public (requires allow_public approval)")
    sp_up.add_argument("--execute", action="store_true", help="Actually execute YouTube API upload (default: dry-run)")
    sp_up.set_defaults(func=_cmd_upload)

    sp_mark = sub.add_parser(
        "mark-posted",
        help="Mark a manually uploaded episode as posted so GitHub auto-deletes its video artifacts after 24h",
    )
    sp_mark.add_argument("episode_dir", help="Episode folder path or episode_id")
    sp_mark.add_argument("--video-id", required=True, help="YouTube video ID (e.g., dQw4w9WgXcQ)")
    sp_mark.add_argument("--privacy", choices=["private", "unlisted", "public"], default="public")
    sp_mark.add_argument("--hours", type=float, default=24.0, help="Hours before auto-cleanup (default: 24)")
    sp_mark.set_defaults(func=_cmd_mark_posted)

    sp_clean = sub.add_parser(
        "cleanup-posted",
        help="Delete GitHub Actions video artifacts, Release media & local renders >=24h after YouTube post",
    )
    sp_clean.add_argument(
        "--hours",
        type=float,
        default=None,
        help="Override retention window in hours (default: receipt value = 24h)",
    )
    sp_clean.add_argument("--dry-run", action="store_true", help="Preview what would be deleted without deleting")
    sp_clean.add_argument("--episode-id", default=None, help="Limit cleanup to one specific episode_id")
    sp_clean.add_argument(
        "--github-repo",
        default=None,
        help="owner/repo for GitHub Actions artifact cleanup (defaults to GITHUB_REPOSITORY env)",
    )
    sp_clean.set_defaults(func=_cmd_cleanup_posted)

    sp_copy = sub.add_parser(
        "copyright-check",
        help="Run Copyright & YouTube YPP Originality Shield on an episode",
    )
    sp_copy.add_argument("episode_dir", help="Path to episode folder or episode.json")
    sp_copy.set_defaults(func=_cmd_copyright_check)

    sp_daily = sub.add_parser(
        "daily-prepare",
        help="Select/generate next daily copyright-free episode, run QC + Copyright Shield, render MP4 & review card",
    )
    sp_daily.add_argument("--episode-dir", default=None, help="Optional explicit episode folder")
    sp_daily.add_argument("--format", choices=["auto", "short", "long"], default="auto")
    sp_daily.add_argument(
        "--tts-provider",
        default="dry-run",
        help="auto | omnivoice | voicestudio | google-chirp3 | edge-tts | dry-run",
    )
    sp_daily.add_argument("--render-mp4", action="store_true", help="Render broadcast H.264/AAC MP4")
    sp_daily.add_argument("--fps", type=int, default=24)
    sp_daily.add_argument("--artifact-name", default=None)
    sp_daily.add_argument("--run-url", default=None)
    sp_daily.add_argument("--no-mark-queued", action="store_true")
    sp_daily.set_defaults(func=_cmd_daily_prepare)

    sp_parse = sub.add_parser(
        "parse-comment",
        help="Parse an owner GitHub Issue comment ('post kro', 'post private', 'skip') into JSON action",
    )
    sp_parse.add_argument("--comment", required=True)
    sp_parse.add_argument("--issue-body", default="")
    sp_parse.set_defaults(func=_cmd_parse_comment)

    sp_pl = sub.add_parser(
        "sync-playlists",
        help="Create/sync all 6 topic-wise YouTube playlists and backfill already-published videos",
    )
    sp_pl.add_argument("--privacy", choices=["public", "unlisted", "private"], default="public")
    sp_pl.add_argument(
        "--execute",
        action="store_true",
        help="Actually create/sync playlists on YouTube (default: safe dry-run preview)",
    )
    sp_pl.set_defaults(func=_cmd_sync_playlists)

    sp_priv = sub.add_parser(
        "set-privacy",
        help="Update visibility (public | unlisted | private) of an already-uploaded YouTube video",
    )
    sp_priv.add_argument("--video-id", required=True)
    sp_priv.add_argument("--privacy", choices=["public", "unlisted", "private"], required=True)
    sp_priv.set_defaults(func=_cmd_set_privacy)

    sp_ch = sub.add_parser(
        "channel-cleanup",
        help="Scan authenticated YouTube channel and delete explicit old video IDs & off-niche keyword videos",
    )
    sp_ch.add_argument("--delete-ids", default="", help="Comma-separated YouTube video IDs to remove")
    sp_ch.add_argument(
        "--remove-keywords",
        default="",
        help="Comma-separated off-niche title keywords to remove (e.g., hanuman,chalisa,bhajan,aarti)",
    )
    sp_ch.add_argument("--execute", action="store_true", help="Actually delete matched videos (default: dry-run)")
    sp_ch.set_defaults(func=_cmd_channel_cleanup)

    sp_opt = sub.add_parser(
        "optimize-old-videos",
        help="Audit why old channel videos have low views and upgrade titles, descriptions, tags, thumbnails & playlists",
    )
    sp_opt.add_argument(
        "--skip-ids",
        default="",
        help="Comma-separated YouTube video IDs to skip (already freshly upgraded)",
    )
    sp_opt.add_argument("--no-thumbnails", action="store_true", help="Skip uploading photo thumbnails")
    sp_opt.add_argument("--no-playlists", action="store_true", help="Skip topic playlist assignment")
    sp_opt.add_argument("--execute", action="store_true", help="Actually apply edits on YouTube (default: dry-run)")
    sp_opt.set_defaults(func=_cmd_optimize_old_videos)

    sp_chb = sub.add_parser(
        "optimize-channel",
        help="Inspect & upgrade YouTube channel description, keywords, country (IN), language (hi) & trailer",
    )
    sp_chb.add_argument("--trailer-id", default="", help="Optional YouTube video ID to set as channel trailer")
    sp_chb.add_argument("--banner", default="", help="Path to 2560x1440 channel banner JPG/PNG to upload live")
    sp_chb.add_argument("--execute", action="store_true", help="Actually update channel branding on YouTube")
    sp_chb.set_defaults(func=_cmd_optimize_channel)

    sp_ls = sub.add_parser(
        "link-series",
        help="Audit connected video order, create ordered series playlists (Ep 1..9 & Part 1..3), and cross-link all descriptions",
    )
    sp_ls.add_argument("--execute", action="store_true", help="Apply ordered playlists & cross-linked descriptions live")
    sp_ls.set_defaults(func=_cmd_link_series)

    sp_gb = sub.add_parser(
        "growth-boost",
        help="Upload Subscribe Watermark, organize Homepage Shelves, fix Chapters & post engaging First Comments on all 15 videos",
    )
    sp_gb.add_argument("--watermark", default="assets/branding/deep_explains_watermark_150.png", help="150x150 circular watermark PNG")
    sp_gb.add_argument("--execute", action="store_true", help="Apply all growth upgrades live on YouTube")
    sp_gb.set_defaults(func=_cmd_growth_boost)

    sp_fa = sub.add_parser(
        "full-audit",
        help="Verify new DP, audit all videos' niche/category/language/madeForKids & upload Hindi SRT captions",
    )
    sp_fa.add_argument("--execute", action="store_true", help="Apply any metadata/language fixes & upload Hindi SRT captions")
    sp_fa.set_defaults(func=_cmd_full_audit)

    sp_mn = sub.add_parser(
        "maintain",
        help="QUOTA-OPTIMAL single-pass channel maintenance: SEO + cross-links + tags + thumbnails + comments + series playlists in ONE update per video",
    )
    sp_mn.add_argument("--execute", action="store_true", help="Apply the fixes live on YouTube")
    sp_mn.add_argument("--no-thumbnails", action="store_true", help="Skip thumbnail re-upload")
    sp_mn.add_argument("--no-comments", action="store_true", help="Skip first creator comments")
    sp_mn.add_argument("--no-series", action="store_true", help="Skip ordered series playlist sync")
    sp_mn.set_defaults(func=_cmd_maintain)

    sp_un = sub.add_parser(
        "unsubscribe",
        help="Unsubscribe from every channel except the keep-list (dry-run unless --execute)",
    )
    sp_un.add_argument("--keep", default="Kaal Chakra", help="Comma-separated channel titles to keep")
    sp_un.add_argument("--execute", action="store_true", help="Actually unsubscribe live (irreversible)")
    sp_un.set_defaults(func=_cmd_unsubscribe)

    sp_dash = sub.add_parser("dashboard", help="Launch Deep Explains Studio live web console")
    sp_dash.add_argument("--host", default="0.0.0.0")
    sp_dash.add_argument("--port", type=int, default=8080)
    sp_dash.set_defaults(func=_cmd_dashboard)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
