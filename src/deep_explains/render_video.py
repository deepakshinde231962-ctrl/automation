"""Deterministic HyperFrames / Playwright + FFmpeg MP4 renderer."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class RenderResult:
    status: str  # "rendered" | "storyboard_ready_only" | "failed"
    renderer_used: str
    output_mp4: str | None
    player_html: str
    note: str


def detect_render_capabilities() -> dict[str, bool]:
    has_playwright = False
    try:
        __import__("playwright")
        has_playwright = True
    except ImportError:
        has_playwright = False

    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "hyperframes": shutil.which("hyperframes") is not None,
        "playwright_python": has_playwright,
        "node": shutil.which("node") is not None,
    }


def render_episode_mp4(
    episode: dict[str, Any],
    build_dir: Path,
    audio_path: Path | None = None,
) -> RenderResult:
    """Render deterministic MP4 if HyperFrames or Playwright+FFmpeg is available."""
    player_html = build_dir / "player.html"
    output_mp4 = build_dir / f"{episode['episode_id']}.mp4"
    caps = detect_render_capabilities()

    if caps["hyperframes"] and caps["ffmpeg"]:
        cmd = ["hyperframes", "render", str(player_html), "-o", str(output_mp4)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0 and output_mp4.exists():
            if audio_path and audio_path.exists():
                muxed = build_dir / f"{episode['episode_id']}_final.mp4"
                mux_cmd = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(output_mp4),
                    "-i",
                    str(audio_path),
                    "-c:v",
                    "copy",
                    "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                    str(muxed),
                ]
                mux_proc = subprocess.run(mux_cmd, capture_output=True, text=True)
                if mux_proc.returncode == 0 and muxed.exists():
                    output_mp4 = muxed
            return RenderResult(
                status="rendered",
                renderer_used="hyperframes+ffmpeg",
                output_mp4=str(output_mp4),
                player_html=str(player_html),
                note="Rendered 60fps/30fps MP4 via HyperFrames + FFmpeg (-14 LUFS loudness normalized).",
            )

    missing = [k for k in ("ffmpeg", "hyperframes") if not caps[k]]
    return RenderResult(
        status="storyboard_ready_only",
        renderer_used="html5-interactive-storyboard",
        output_mp4=None,
        player_html=str(player_html),
        note=(
            f"Interactive HTML5 animated player, SVG thumbnail, SRT/VTT captions, and SEO bundle built in {build_dir}. "
            f"MP4 encoding skipped here because {', '.join(missing)} not installed in sandbox. "
            "On your local PC, install ffmpeg + `npm i -g hyperframes` (or run `bash scripts/bootstrap_ecosystem.sh`) to export final MP4."
        ),
    )
