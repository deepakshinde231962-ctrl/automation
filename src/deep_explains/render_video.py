"""Deterministic Broadcast MP4 & PNG Thumbnail Renderer (SVG/HarfBuzz + FFmpeg / HyperFrames)."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from deep_explains.svg_video_renderer import (
    find_ffmpeg_binary,
    render_broadcast_mp4,
    render_thumbnail_png,
)


@dataclass
class RenderResult:
    status: str  # "rendered" | "storyboard_ready_only" | "failed"
    renderer_used: str
    output_mp4: str | None
    thumbnail_png: str | None
    player_html: str
    note: str
    duration_seconds: float | None = None
    size_bytes: int | None = None


def detect_render_capabilities() -> dict[str, bool]:
    has_resvg = False
    try:
        __import__("resvg_py")
        has_resvg = True
    except ImportError:
        has_resvg = False

    has_playwright = False
    try:
        __import__("playwright")
        has_playwright = True
    except ImportError:
        has_playwright = False

    ffmpeg_bin = find_ffmpeg_binary()
    return {
        "ffmpeg": ffmpeg_bin is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "resvg_py": has_resvg,
        "hyperframes": shutil.which("hyperframes") is not None,
        "playwright_python": has_playwright,
        "node": shutil.which("node") is not None,
    }


def render_episode_mp4(
    episode: dict[str, Any],
    build_dir: Path,
    audio_path: Path | None = None,
    render_mp4: bool = False,
    fps: int = 24,
) -> RenderResult:
    """Render crisp PNG thumbnail + deterministic MP4 via resvg-py+FFmpeg or HyperFrames."""
    player_html = build_dir / "player.html"
    thumb_svg_path = build_dir / "thumbnail.svg"
    thumb_png_path = build_dir / "thumbnail.png"
    output_mp4 = build_dir / f"{episode['episode_id']}.mp4"
    caps = detect_render_capabilities()

    rendered_thumb: str | None = None
    if caps["resvg_py"] and thumb_svg_path.exists():
        try:
            render_thumbnail_png(thumb_svg_path.read_text(encoding="utf-8"), thumb_png_path)
            rendered_thumb = str(thumb_png_path)
        except Exception:
            rendered_thumb = None

    # 1. Preferred zero-browser broadcast engine: resvg-py (HarfBuzz Devanagari) + FFmpeg
    if render_mp4 and caps["resvg_py"] and caps["ffmpeg"]:
        info = render_broadcast_mp4(
            episode=episode,
            output_mp4=output_mp4,
            voiceover_audio=audio_path,
            fps=fps,
            include_music_bed=True,
        )
        return RenderResult(
            status="rendered",
            renderer_used="resvg-harfbuzz+ffmpeg",
            output_mp4=info["output_mp4"],
            thumbnail_png=rendered_thumb,
            player_html=str(player_html),
            duration_seconds=info["duration_seconds"],
            size_bytes=info["size_bytes"],
            note=(
                f"Rendered broadcast {info['width']}x{info['height']} @ {fps}fps H.264/AAC MP4 "
                f"({info['duration_seconds']:.1f}s, {info['size_bytes'] // 1024} KB, -14 LUFS audio)."
            ),
        )

    # 2. Fallback: HyperFrames CLI + FFmpeg
    if render_mp4 and caps["hyperframes"] and caps["ffmpeg"]:
        cmd = ["hyperframes", "render", str(player_html), "-o", str(output_mp4)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode == 0 and output_mp4.exists():
            return RenderResult(
                status="rendered",
                renderer_used="hyperframes+ffmpeg",
                output_mp4=str(output_mp4),
                thumbnail_png=rendered_thumb,
                player_html=str(player_html),
                size_bytes=output_mp4.stat().st_size,
                note="Rendered MP4 via HyperFrames CLI + FFmpeg.",
            )

    missing = [k for k in ("resvg_py", "ffmpeg") if not caps[k]]
    return RenderResult(
        status="storyboard_ready_only",
        renderer_used="html5-interactive-storyboard",
        output_mp4=str(output_mp4) if output_mp4.exists() else None,
        thumbnail_png=rendered_thumb,
        player_html=str(player_html),
        note=(
            f"Interactive HTML5 player, thumbnail, SRT/VTT captions, and SEO bundle built in {build_dir}. "
            + (
                f"Pass `--render-mp4` (with `pip install resvg-py imageio-ffmpeg`) to render final MP4."
                if not render_mp4
                else f"Missing render deps: {', '.join(missing)}. Run `pip install resvg-py imageio-ffmpeg`."
            )
        ),
    )
