"""Deterministic Broadcast SVG -> PNG -> MP4 Renderer (HarfBuzz Devanagari + FFmpeg).

Renders crisp 1080x1920 (Shorts) and 1920x1080 (Long-Form) Hindi motion-graphics
videos directly from `episode.json` using `resvg-py` (Rust HarfBuzz complex-script
shaping for flawless Devanagari ligatures!) + bundled Hind TTF fonts + FFmpeg.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import html
import json
import math
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from deep_explains.audio_design import generate_music_and_sfx_stems, generate_soundtrack_wav
from deep_explains.scene_visuals import image_file_to_data_uri, select_scene_image_paths
from deep_explains.security import ROOT_DIR

# Broadcast natural female Hindi podcast vocal mastering filter (OpenMontage + cinematic-skill):
# Adds warm natural female body (220Hz), trims boxy nasal AI resonance (520Hz),
# lifts studio condenser clarity (3.2kHz), de-esses harsh metallic AI sibilance (6.6kHz & 11kHz),
# applies warm RJ compression, and adds subtle studio booth air so it sounds truly human!
HUMAN_VOCAL_MASTER_FILTER = (
    "highpass=f=95,"
    "equalizer=f=220:t=q:w=1.2:g=3.0,"
    "equalizer=f=520:t=q:w=1.4:g=-1.6,"
    "equalizer=f=3200:t=q:w=1.5:g=1.6,"
    "equalizer=f=6600:t=q:w=1.8:g=-5.0,"
    "equalizer=f=11000:t=q:w=1.4:g=-3.5,"
    "acompressor=threshold=-19dB:ratio=2.6:attack=10:release=140:makeup=2.4,"
    "aecho=0.88:0.90:12:0.045"
)

FONTS_DIR = ROOT_DIR / "assets" / "fonts"
EMOJI_STRIP_RE = re.compile(r"[\U00010000-\U0010FFFF\u2600-\u27BF]+")


def _clean_svg_text(text: str) -> str:
    """Strip emoji codepoints unsupported by Hind TTF so zero tofu boxes render."""
    return EMOJI_STRIP_RE.sub("", text).strip()


def _hind_font_files() -> list[str]:
    files = [
        str(p)
        for p in (
            FONTS_DIR / "Hind-Bold.ttf",
            FONTS_DIR / "Hind-SemiBold.ttf",
            FONTS_DIR / "Hind-Regular.ttf",
        )
        if p.exists()
    ]
    return files


def _hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (245, 183, 0, alpha)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


KEN_BURNS_OVERSAMPLE = 1.12


def _bake_scene_photo_canvas(
    photo_path: Path,
    width: int,
    height: int,
    layout: str,
    acc_hex: str,
    is_short: bool,
    n_bars: int,
    out_png: Path,
) -> Path:
    """Pre-render a scene's photo backdrop + framed editorial card ONCE per scene via Pillow (25x faster).

    The canvas is baked at KEN_BURNS_OVERSAMPLE so the compositor can pan a `width x height` window
    across it (a still backdrop reads as a slideshow; a slow push-in reads as film).
    """
    width = int(width * KEN_BURNS_OVERSAMPLE)
    height = int(height * KEN_BURNS_OVERSAMPLE)
    from PIL import Image, ImageDraw, ImageOps  # type: ignore

    photo = Image.open(photo_path).convert("RGB")
    bg_fit = ImageOps.fit(photo, (width, height), method=Image.Resampling.LANCZOS).convert("RGBA")

    # Deep midnight-navy gradient base + editorial photo blend
    base = Image.new("RGBA", (width, height), (5, 8, 20, 255))
    photo_alpha = int(255 * (0.46 if is_short else 0.56))
    bg_fit.putalpha(photo_alpha)
    canvas = Image.alpha_composite(base, bg_fit)

    # Top/bottom editorial gradient scrim so headlines & captions always pop crisply.
    # The tint follows the scene's accent colour, which the storyboard already varies by mood
    # (shock = warm red, comparison = blue, checklist = green), so consecutive scenes do not
    # all sit on the same navy wash.
    scrim = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw_s = ImageDraw.Draw(scrim)
    tint = _hex_to_rgba(acc_hex, 255)[:3]
    base_tint = (5, 8, 20)
    mix = lambda k: tuple(int(base_tint[i] * (1 - k) + tint[i] * k) for i in range(3))  # noqa: E731
    edge_rgb = mix(0.22)
    mid_rgb = mix(0.06)
    for y in range(0, height, 4):
        frac = y / max(1, height - 1)
        # Darker at top & bottom, clearer in middle
        a_f = 0.72 * ((2.0 * frac - 1.0) ** 2) + 0.30
        a_i = max(0, min(230, int(a_f * 255)))
        rgb = edge_rgb if abs(frac - 0.5) > 0.25 else mid_rgb
        draw_s.rectangle([(0, y), (width, min(height, y + 4))], fill=(*rgb, a_i))
    canvas = Image.alpha_composite(canvas, scrim)

    # On 9:16 Shorts, also place a crisp, full-clarity rounded cinema photo card cleanly below hero box
    if is_short:
        if layout == "shock_hero":
            fy, fh = 1045, 390
        elif layout in {"stamp_alert", "comparison_cards"}:
            fy, fh = 1125, 325
        elif layout == "split_bars":
            fy, fh = (1115, 335) if n_bars <= 2 else (1315, 150)
        else:
            fy, fh = 0, 0

        if fh >= 150:
            fw = 900
            fx = (width - fw) // 2
            # Glowing accent frame border behind photo card
            border_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            bdraw = ImageDraw.Draw(border_layer)
            bdraw.rounded_rectangle(
                [(fx - 4, fy - 4), (fx + fw + 4, fy + fh + 4)],
                radius=32,
                fill=(5, 8, 20, 190),
                outline=_hex_to_rgba(acc_hex, 225),
                width=4,
            )
            canvas = Image.alpha_composite(canvas, border_layer)

            # Rounded clipped full-clarity editorial photo card
            card_img = ImageOps.fit(photo, (fw, fh), method=Image.Resampling.LANCZOS).convert("RGBA")
            mask = Image.new("L", (fw, fh), 0)
            ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (fw, fh)], radius=28, fill=255)
            card_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            card_layer.paste(card_img, (fx, fy), mask)
            canvas = Image.alpha_composite(canvas, card_layer)

    canvas.convert("RGB").save(out_png, format="JPEG", quality=92)
    return out_png


def _ken_burns_frame(
    canvas_path: Path,
    width: int,
    height: int,
    progress: float,
    direction: int = 1,
) -> "object":
    """Return a `width x height` crop of an oversized canvas, panned across the scene's duration.

    A still photo behind moving text reads as a slide; a slow push-in reads as film. The canvas is
    rendered at 1.12x so there is always spare pixel to pan into, and the motion is clamped to the
    canvas bounds so no edge ever shows.

    `direction` alternates per scene (1 = push in from the left, -1 = drift right) so consecutive
    scenes do not repeat the same move.
    """
    from PIL import Image  # type: ignore

    img = Image.open(canvas_path).convert("RGB")
    cw, ch = img.size
    zmax = min(cw / width, ch / height)          # how much we can zoom before running out of pixel
    zoom = 1.0 + 0.10 * max(0.0, min(1.0, progress))   # 1.00 -> 1.10 over the scene
    crop_w = int(cw / (zoom * zmax))
    crop_h = int(ch / (zoom * zmax))
    max_x = max(0, cw - crop_w)
    max_y = max(0, ch - crop_h)
    # Horizontal drift with the scene; a third of the vertical range keeps the subject in frame.
    x = int(max_x * (0.5 + 0.45 * direction * (progress - 0.5)))
    x = max(0, min(max_x, x))
    y = int(max_y * 0.5)
    return img.resize((width, height), Image.Resampling.LANCZOS) if (crop_w, crop_h) == (cw, ch) \
        else img.crop((x, y, x + crop_w, y + crop_h)).resize((width, height), Image.Resampling.LANCZOS)

def _render_composite_worker(task: tuple[str, str | None, float, int, int, int]) -> bytes:
    """Render the vector overlay and composite it onto a slowly panning photo canvas.

    Task shape: (svg, bg_path, progress, direction, width, height). `progress` is how far through the
    scene we are (0..1) and drives the Ken Burns crop, so the backdrop moves while the text is static.
    """
    import io
    from PIL import Image  # type: ignore

    svg_string, bg_path_str, progress, direction, width, height = task
    overlay_png = _render_svg_worker(svg_string)
    if not bg_path_str:
        return overlay_png

    bg_path = Path(bg_path_str)
    try:
        bg = _ken_burns_frame(bg_path, width, height, progress, direction).convert("RGBA")
    except Exception:
        bg = Image.open(bg_path).convert("RGBA")
    ov = Image.open(io.BytesIO(overlay_png)).convert("RGBA")
    comp = Image.alpha_composite(bg, ov).convert("RGB")
    buf = io.BytesIO()
    comp.save(buf, format="JPEG", quality=91)
    return buf.getvalue()


def _render_svg_worker(svg_string: str) -> bytes:
    import resvg_py  # type: ignore

    font_files = _hind_font_files()
    if font_files:
        return resvg_py.svg_to_bytes(
            svg_string=svg_string,
            skip_system_fonts=True,
            font_files=font_files,
            font_family="Hind",
        )
    return resvg_py.svg_to_bytes(
        svg_string=svg_string,
        font_dirs=[str(FONTS_DIR)],
        font_family="Hind",
    )


def find_ffmpeg_binary() -> str | None:
    """Locate system ffmpeg or bundled imageio-ffmpeg binary."""
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg  # type: ignore

        return str(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return None


def probe_media_duration(media_path: Path, ffmpeg_bin: str | None = None) -> float | None:
    """Read exact audio/video duration in seconds using ffprobe or ffmpeg stderr."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            out = subprocess.check_output(
                [
                    ffprobe,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    str(media_path),
                ],
                text=True,
                timeout=15,
            ).strip()
            return float(out)
        except Exception:
            pass

    ff = ffmpeg_bin or find_ffmpeg_binary()
    if not ff:
        return None
    proc = subprocess.run([ff, "-i", str(media_path)], capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "Duration:" in line:
            part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
            hms = part.split(":")
            if len(hms) == 3:
                try:
                    return float(hms[0]) * 3600 + float(hms[1]) * 60 + float(hms[2])
                except ValueError:
                    pass
    return None


def _ease_out_cubic(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def _wrap_hindi(text: str, max_chars: int) -> list[str]:
    words = text.strip().split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip() if cur else w
        if len(cand) <= max_chars:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def _format_inr(num: int) -> str:
    """Format integer using Indian numbering system (e.g., 60,000 or 43,31,000)."""
    sign = "-" if num < 0 else ""
    s = str(abs(int(num)))
    if len(s) <= 3:
        return f"{sign}₹{s}"
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    groups.reverse()
    return f"{sign}₹{','.join(groups)},{last3}"


def _active_caption_chunk_with_progress(scene: dict[str, Any], progress: float) -> tuple[str, float]:
    """Return active 7-word caption chunk and within-chunk progress [0.0..1.0]."""
    narration = str(scene.get("narration", "") or scene.get("caption", "")).strip()
    if not narration:
        return "", 0.0
    words = narration.split()
    if len(words) <= 8:
        return narration, max(0.0, min(1.0, progress))
    chunk_size = 7
    chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
    pos = max(0.0, min(0.9999, progress)) * len(chunks)
    idx = min(len(chunks) - 1, int(pos))
    chunk_prog = pos - idx
    return chunks[idx], chunk_prog


def _active_caption_chunk(scene: dict[str, Any], progress: float) -> str:
    """Split scene narration into kinetic 7-word subtitle chunks synced across the scene."""
    return _active_caption_chunk_with_progress(scene, progress)[0]


def retime_scenes_to_duration(scenes: list[dict[str, Any]], target_duration: float) -> list[dict[str, Any]]:
    """Proportionally retime scene start/end timestamps to match real voiceover duration."""
    if not scenes:
        return []
    orig_total = max(float(s.get("end", 0.0)) for s in scenes)
    if orig_total <= 0.1 or target_duration <= 0.5:
        return [dict(s) for s in scenes]
    scale = target_duration / orig_total
    retimed: list[dict[str, Any]] = []
    for s in scenes:
        ns = dict(s)
        ns["start"] = round(float(s.get("start", 0.0)) * scale, 3)
        ns["end"] = round(float(s.get("end", 0.0)) * scale, 3)
        retimed.append(ns)
    retimed[-1]["end"] = round(target_duration, 3)
    return retimed


def apply_scene_timing_json(
    scenes: list[dict[str, Any]],
    timing_json_path: Path,
) -> tuple[list[dict[str, Any]], float] | None:
    """Lock every scene's start/end directly to exact millisecond per-scene TTS timings."""
    if not timing_json_path.exists():
        return None
    try:
        payload = json.loads(timing_json_path.read_text(encoding="utf-8"))
        entries = payload.get("scenes", [])
        if len(entries) != len(scenes) or not entries:
            return None
        timed: list[dict[str, Any]] = []
        for s, entry in zip(scenes, entries):
            ns = dict(s)
            ns["start"] = round(float(entry["start"]), 3)
            ns["end"] = round(float(entry["end"]), 3)
            timed.append(ns)
        total = round(float(payload.get("total_duration", timed[-1]["end"])), 3)
        if total <= 0.5:
            return None
        return timed, total
    except Exception:
        return None


def _ease_out_back(x: float) -> float:
    """Tactile spring-overshoot easing (inspired by brag + cinematic-skill rubber stamp slam)."""
    x = max(0.0, min(1.0, x))
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * ((x - 1.0) ** 3) + c1 * ((x - 1.0) ** 2)


def _render_karaoke_caption_lines(
    cap_lines: list[str],
    chunk_progress: float,
    cx: int,
    caption_y: int,
    is_short: bool,
) -> str:
    """Render Hindi caption lines with bright gold active-phrase karaoke emphasis (2-word stride)."""
    all_words = [w for line in cap_lines for w in line.split()]
    if not all_words:
        return ""
    # Highlight 2-word active groups (smooth natural reading rhythm + 2x faster PNG frame reuse!)
    n_groups = max(1, (len(all_words) + 1) // 2)
    active_group = min(n_groups - 1, max(0, int(chunk_progress * n_groups)))
    active_lo = active_group * 2
    active_hi = active_lo + 1
    font_size = 44 if is_short else 42
    base_y = caption_y + (72 if len(cap_lines) == 1 else 64)

    svg_out: list[str] = []
    word_cursor = 0
    for ci, line in enumerate(cap_lines):
        words = line.split()
        spans: list[str] = []
        for wi, w in enumerate(words):
            sep = " " if wi > 0 else ""
            if active_lo <= word_cursor <= active_hi:
                spans.append(f'{sep}<tspan fill="#F5B700">{html.escape(w)}</tspan>')
            elif word_cursor < active_lo:
                spans.append(f'{sep}<tspan fill="#FFFFFF">{html.escape(w)}</tspan>')
            else:
                spans.append(f'{sep}<tspan fill="#CBD5E1">{html.escape(w)}</tspan>')
            word_cursor += 1
        svg_out.append(
            f'<text x="{cx}" y="{base_y + ci * 54}" text-anchor="middle" fill="#FFFFFF" '
            f'font-family="Hind" font-size="{font_size}" font-weight="700">{"".join(spans)}</text>'
        )
    return "".join(svg_out)


ANIM_WINDOWS_SECONDS = {
    "shock_hero": 2.4,
    "split_bars": 1.35,
    "stamp_alert": 0.65,
    "comparison_cards": 0.75,
    "checklist_cta": 2.2,
    "end_card": 1.5,
}


def anim_window_seconds(layout: str) -> float:
    """Seconds at the start of a scene where its entrance animation plays.

    Shared by render_frame_svg (which steps animation at ~12Hz and snaps later holds to 2s buckets)
    and by render_broadcast_mp4's SVG cache, which must bucket timestamps by exactly the same rule -
    if the two ever disagree, the cache would hand back a frame from the wrong moment.
    """
    return ANIM_WINDOWS_SECONDS.get(layout, 1.0)


def render_frame_svg(
    episode: dict[str, Any],
    scenes: list[dict[str, Any]],
    t: float,
    total_duration: float,
    width: int,
    height: int,
    include_photos: bool = True,
) -> str:
    """Generate a single deterministic SVG frame at timestamp `t`."""
    is_short = height > width

    # Find active scene
    scene = scenes[-1]
    scene_idx = len(scenes) - 1
    for i, s in enumerate(scenes):
        if float(s["start"]) <= t < float(s["end"]):
            scene = s
            scene_idx = i
            break

    s_start = float(scene["start"])
    s_end = max(s_start + 0.1, float(scene["end"]))
    local_t = max(0.0, t - s_start)
    scene_dur = s_end - s_start
    progress = max(0.0, min(1.0, local_t / scene_dur))
    # Quantize ambient motion outside active animation windows so static subtitle holds
    # reuse cached PNG frames cleanly (10x faster 1080p renders with zero visual loss).
    layout = str(scene.get("layout", "shock_hero"))
    anim_win = anim_window_seconds(layout)
    in_anim = local_t <= anim_win

    # During animation step smoothly at ~12Hz; during settled holds snap cleanly to subtitle step
    eff_local_t = (round(local_t * 12.0) / 12.0) if in_anim else anim_win + 1.0
    eff_t_display = round(t, 1) if in_anim else float(int(t // 2) * 2)
    overall_pct = max(0.0, min(1.0, (t if in_anim else eff_t_display) / max(0.1, total_duration)))

    enter = _ease_out_cubic(min(1.0, eff_local_t / 0.42))

    accent_map = {
        "danger": ("#FF4D5A", "#3B1120", "#FFE4E6"),
        "safe": ("#22D3A6", "#0D2F2A", "#CCFBF1"),
        "gold": ("#F5B700", "#332609", "#FEF3C7"),
    }
    accent_key = str(scene.get("accent", "danger"))
    acc_fg, acc_bg, acc_soft = accent_map.get(accent_key, accent_map["danger"])

    # Subtle animated grid drift during transitions, calm locked grid during reading
    grid_shift = ((s_start + eff_local_t) * 18.0) % 64.0
    cx = width // 2

    # Layout coordinates tuned separately for 9:16 mobile Shorts safe zone vs 16:9 widescreen
    badge_y = 260 if is_short else 125
    head_y = 430 if is_short else 255
    hero_top = 620 if is_short else 360
    caption_y = 1495 if is_short else 885
    footer_y = 1790 if is_short else 1040

    # Subtle screen shake on stamp impact
    shake_x = 0.0
    shake_y = 0.0
    if layout == "stamp_alert" and 0.12 <= eff_local_t <= 0.36:
        mag = (1.0 - (eff_local_t - 0.12) / 0.24) * 14.0
        shake_x = math.sin(eff_local_t * 95.0) * mag
        shake_y = math.cos(eff_local_t * 82.0) * mag * 0.6

    # Build grid lines
    grid_lines = []
    step = 80
    for gx in range(-step, width + step, step):
        x = gx + grid_shift
        grid_lines.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{height}"/>')
    for gy in range(-step, height + step, step):
        y = gy + grid_shift * 0.6
        grid_lines.append(f'<line x1="0" y1="{y:.1f}" x2="{width}" y2="{y:.1f}"/>')

    # Badge + Headline SVG
    badge_txt = html.escape(str(scene.get("badge", "DEEP EXPLAINS")))
    badge_w = max(280, min(width - 140, len(badge_txt) * (20 if is_short else 22) + 84))
    head_lines = _wrap_hindi(str(scene.get("headline", "")), 18 if is_short else 32)[:2]
    head_size = 76 if is_short else 74
    slide_y = (1.0 - enter) * 34.0

    head_svg_parts = []
    for li, line in enumerate(head_lines):
        ly = head_y + li * (head_size + 18) + slide_y
        fill = "#FFFFFF" if li == 0 else "#F5B700"
        head_svg_parts.append(
            f'<text x="{cx}" y="{ly:.1f}" text-anchor="middle" fill="{fill}" '
            f'font-family="Hind" font-size="{head_size}" font-weight="700" opacity="{enter:.2f}">'
            f'{html.escape(line)}</text>'
        )

    # Hero body by layout
    hero_svg = ""

    if layout == "shock_hero":
        sub_lines = _wrap_hindi(str(scene.get("subtext", "")), 28 if is_short else 48)[:2]
        sub_svg = ""
        for si, sl in enumerate(sub_lines):
            sub_svg += (
                f'<text x="{cx}" y="{hero_top + si * 54:.1f}" text-anchor="middle" fill="#E2E8F0" '
                f'font-family="Hind" font-size="{42 if is_short else 40}" font-weight="600" opacity="{enter:.2f}">'
                f'{html.escape(sl)}</text>'
            )
        from_val = int(scene.get("counter_from", 60000))
        to_val = int(scene.get("counter_to", 59100))
        cnt_p = _ease_out_cubic(min(1.0, max(0.0, (eff_local_t - 0.3) / 1.9)))
        cur_val = int(round(from_val + (to_val - from_val) * cnt_p))
        box_w = 820 if is_short else 760
        box_h = 260 if is_short else 220
        box_x = cx - box_w // 2
        box_y = hero_top + 145
        pulse = 1.0 + (0.025 * math.sin(eff_local_t * 6.0) if in_anim else 0.0)
        # Animated felt-tip highlighter marker swipe behind ₹ figure (cinematic-skill)
        hl_p = _ease_out_cubic(min(1.0, max(0.0, (eff_local_t - 0.55) / 0.55)))
        hl_w = (box_w - 140) * hl_p
        hero_svg = f"""
          {sub_svg}
          <g transform="translate({cx},{box_y + box_h/2}) scale({pulse:.3f}) translate({-cx},{-(box_y + box_h/2)})">
            <rect x="{box_x}" y="{box_y}" width="{box_w}" height="{box_h}" rx="34" fill="{acc_bg}" stroke="{acc_fg}" stroke-width="6"/>
            <rect x="{box_x + 70}" y="{box_y + 110}" width="{hl_w:.1f}" height="102" rx="18" fill="#F5B700" fill-opacity="0.16"/>
            <text x="{cx}" y="{box_y + 72}" text-anchor="middle" fill="#CBD5E1" font-family="Hind" font-size="30" font-weight="700" letter-spacing="3">LIVE AMOUNT</text>
            <text x="{cx}" y="{box_y + 196}" text-anchor="middle" fill="#F5B700" font-family="Hind" font-size="{114 if is_short else 108}" font-weight="700">{html.escape(_format_inr(cur_val))}</text>
          </g>
        """

    elif layout == "split_bars":
        bars = list(scene.get("bars", []))
        card_w = 880 if is_short else 1240
        card_x = cx - card_w // 2
        bar_parts = []
        for bi, bar in enumerate(bars[:3]):
            by = hero_top + 20 + bi * (230 if is_short else 190)
            tone = str(bar.get("tone", "danger"))
            bfg, bbg, _ = accent_map.get(tone, accent_map["danger"])
            target_pct = max(5.0, min(100.0, float(bar.get("percent", 50))))
            bar_p = _ease_out_cubic(min(1.0, max(0.0, (eff_local_t - 0.18 * bi) / 0.85)))
            cur_pct = target_pct * bar_p
            track_w = card_w - 88
            fill_w = max(24.0, track_w * (cur_pct / 100.0))
            bar_parts.append(f"""
              <rect x="{card_x}" y="{by}" width="{card_w}" height="{188 if is_short else 156}" rx="28" fill="#101935" stroke="{bfg}" stroke-width="3" opacity="{enter:.2f}"/>
              <text x="{card_x + 44}" y="{by + 68}" fill="#F8FAFC" font-family="Hind" font-size="{38 if is_short else 36}" font-weight="700">{html.escape(str(bar.get('label', '')))}</text>
              <text x="{card_x + card_w - 44}" y="{by + 70}" text-anchor="end" fill="{bfg}" font-family="Hind" font-size="{46 if is_short else 44}" font-weight="700">{html.escape(str(bar.get('value', '')))}</text>
              <rect x="{card_x + 44}" y="{by + 105}" width="{track_w}" height="38" rx="19" fill="#1E293B"/>
              <rect x="{card_x + 44}" y="{by + 105}" width="{fill_w:.1f}" height="38" rx="19" fill="{bfg}"/>
            """)
        hero_svg = "\n".join(bar_parts)

    elif layout == "stamp_alert":
        stamp_txt = html.escape(str(scene.get("stamp", "TRAP ALERT")))
        # Spring-overshoot rubber stamp slam (brag + cinematic-skill tactile impact)
        stamp_p = _ease_out_back(min(1.0, eff_local_t / 0.30))
        scale = max(0.92, 1.85 - 0.85 * stamp_p)
        stamp_w = 780 if is_short else 840
        stamp_h = 170 if is_short else 160
        sy = hero_top + 40
        sub_lines = _wrap_hindi(str(scene.get("subtext", "")), 26 if is_short else 46)[:3]
        sub_svg = ""
        for si, sl in enumerate(sub_lines):
            sub_svg += (
                f'<text x="{cx}" y="{sy + stamp_h + 100 + si * 58:.1f}" text-anchor="middle" fill="#F8FAFC" '
                f'font-family="Hind" font-size="{44 if is_short else 42}" font-weight="700" opacity="{enter:.2f}">'
                f'{html.escape(sl)}</text>'
            )
        hero_svg = f"""
          <g transform="translate({cx},{sy + stamp_h/2}) rotate(-6) scale({scale:.3f}) translate({-cx},{-(sy + stamp_h/2)})" opacity="{min(1.0, eff_local_t / 0.12):.2f}">
            <rect x="{cx - stamp_w//2}" y="{sy}" width="{stamp_w}" height="{stamp_h}" rx="22" fill="rgba(255,77,90,0.16)" stroke="#FF4D5A" stroke-width="10"/>
            <text x="{cx}" y="{sy + stamp_h//2 + 24}" text-anchor="middle" fill="#FF4D5A" font-family="Hind" font-size="{64 if is_short else 66}" font-weight="700" letter-spacing="4">{stamp_txt}</text>
          </g>
          {sub_svg}
        """

    elif layout == "comparison_cards":
        left = scene.get("left", {})
        right = scene.get("right", {})
        l_fg, l_bg, _ = accent_map.get(str(left.get("tone", "danger")), accent_map["danger"])
        r_fg, r_bg, _ = accent_map.get(str(right.get("tone", "safe")), accent_map["safe"])
        gap = 36
        cw = (width - 140 - gap) // 2 if is_short else 660
        ch = 440 if is_short else 340
        lx = cx - cw - gap // 2
        rx = cx + gap // 2
        cy = hero_top + 40
        slide_x = (1.0 - enter) * 60.0
        l_sub = _wrap_hindi(str(left.get("sub", "")), 16 if is_short else 28)[:2]
        r_sub = _wrap_hindi(str(right.get("sub", "")), 16 if is_short else 28)[:2]
        l_sub_svg = "".join(
            f'<text x="{lx + cw//2}" y="{cy + 295 + i*44}" text-anchor="middle" fill="#E2E8F0" font-family="Hind" font-size="{32 if is_short else 30}" font-weight="600">{html.escape(line)}</text>'
            for i, line in enumerate(l_sub)
        )
        r_sub_svg = "".join(
            f'<text x="{rx + cw//2}" y="{cy + 295 + i*44}" text-anchor="middle" fill="#E2E8F0" font-family="Hind" font-size="{32 if is_short else 30}" font-weight="600">{html.escape(line)}</text>'
            for i, line in enumerate(r_sub)
        )
        hero_svg = f"""
          <g transform="translate({-slide_x:.1f},0)" opacity="{enter:.2f}">
            <rect x="{lx}" y="{cy}" width="{cw}" height="{ch}" rx="30" fill="{l_bg}" stroke="{l_fg}" stroke-width="5"/>
            <text x="{lx + cw//2}" y="{cy + 78}" text-anchor="middle" fill="#CBD5E1" font-family="Hind" font-size="32" font-weight="700">{html.escape(str(left.get('title', '')))}</text>
            <text x="{lx + cw//2}" y="{cy + 205}" text-anchor="middle" fill="{l_fg}" font-family="Hind" font-size="{72 if is_short else 80}" font-weight="700">{html.escape(str(left.get('big', '')))}</text>
            {l_sub_svg}
          </g>
          <g transform="translate({slide_x:.1f},0)" opacity="{enter:.2f}">
            <rect x="{rx}" y="{cy}" width="{cw}" height="{ch}" rx="30" fill="{r_bg}" stroke="{r_fg}" stroke-width="5"/>
            <text x="{rx + cw//2}" y="{cy + 78}" text-anchor="middle" fill="#CBD5E1" font-family="Hind" font-size="32" font-weight="700">{html.escape(str(right.get('title', '')))}</text>
            <text x="{rx + cw//2}" y="{cy + 205}" text-anchor="middle" fill="{r_fg}" font-family="Hind" font-size="{72 if is_short else 80}" font-weight="700">{html.escape(str(right.get('big', '')))}</text>
            {r_sub_svg}
          </g>
          <circle cx="{cx}" cy="{cy + ch//2}" r="48" fill="#F5B700" stroke="#070B18" stroke-width="8"/>
          <text x="{cx}" y="{cy + ch//2 + 13}" text-anchor="middle" fill="#070B18" font-family="Hind" font-size="36" font-weight="700">VS</text>
        """

    elif layout == "checklist_cta":
        items = list(scene.get("items", []))
        card_w = 900 if is_short else 1320
        card_x = cx - card_w // 2
        item_parts = []
        for ii, item in enumerate(items[:4]):
            delay = ii * 0.55
            item_enter = _ease_out_cubic(min(1.0, max(0.0, (eff_local_t - delay) / 0.35)))
            iy = hero_top - 10 + ii * (175 if is_short else 128)
            wrapped = _wrap_hindi(str(item), 34 if is_short else 58)[:2]
            text_svg = "".join(
                f'<text x="{card_x + 42}" y="{iy + (62 if len(wrapped)==1 else 54) + wi*44}" fill="#F8FAFC" font-family="Hind" font-size="{36 if is_short else 34}" font-weight="700">{html.escape(wl)}</text>'
                for wi, wl in enumerate(wrapped)
            )
            item_parts.append(f"""
              <g opacity="{max(0.15, item_enter):.2f}" transform="translate({(1.0-item_enter)*36:.1f},0)">
                <rect x="{card_x}" y="{iy}" width="{card_w}" height="{142 if is_short else 108}" rx="22" fill="#101935" stroke="rgba(245,183,0,0.55)" stroke-width="3"/>
                <rect x="{card_x}" y="{iy}" width="12" height="{142 if is_short else 108}" rx="6" fill="#F5B700"/>
                {text_svg}
              </g>
            """)
        cta_txt = html.escape(_clean_svg_text(str(scene.get("cta", "Deep Explains Subscribe करो"))))
        cta_y = hero_top + len(items[:4]) * (175 if is_short else 128) + 28
        cta_w = 820 if is_short else 940
        cta_pulse = 1.0 + (0.025 * math.sin(eff_local_t * 7.0) if in_anim else 0.0)
        item_parts.append(f"""
          <g transform="translate({cx},{cta_y + 45}) scale({cta_pulse:.3f}) translate({-cx},{-(cta_y + 45)})">
            <rect x="{cx - cta_w//2}" y="{cta_y}" width="{cta_w}" height="92" rx="46" fill="#F5B700"/>
            <text x="{cx}" y="{cta_y + 58}" text-anchor="middle" fill="#070B18" font-family="Hind" font-size="{36 if is_short else 38}" font-weight="700">{cta_txt}</text>
          </g>
        """)
        hero_svg = "\n".join(item_parts)

    elif layout == "end_card":
        suggestions = scene.get("end_suggestions", [])[:2]
        if len(suggestions) < 2:
            # Only LIVE long-form videos — never point the end card at a deleted 3-4 min part
            suggestions = [
                {"id": "TJDoMCDD8_I", "title": "Psychology of Money: 7 Niyam (11 min)", "label": "BEST LONG"},
                {"id": "maxJ9zL0LP0", "title": "₹40K Salary के 5 Money Traps (11 min)", "label": "BEST LONG"},
            ]
        # Responsive card sizes: Shorts vertical has less width
        if is_short:
            card_w, card_h, gap = 860, 360, 28
            card_y = hero_top + 18
        else:
            card_w, card_h, gap = 680, 300, 36
            card_y = hero_top + 30
        left_x = cx - card_w - gap//2
        right_x = cx + gap//2
        cards = []
        for idx, sug in enumerate(suggestions):
            x = left_x if idx == 0 else right_x
            label = html.escape(str(sug.get("label", f"VIDEO {idx+1}")))
            # Keep title to 2 lines max
            title_raw = str(sug.get("title", ""))[:42]
            title_lines = _wrap_hindi(title_raw, 20 if is_short else 24)[:2]
            vid = html.escape(str(sug.get("id", "")))
            title_svg = "".join(
                f'<text x="{x + card_w//2}" y="{card_y + 138 + ti*34}" text-anchor="middle" fill="#FFFFFF" font-family="Hind" font-size="{26 if is_short else 24}" font-weight="700">{html.escape(tl)}</text>'
                for ti, tl in enumerate(title_lines)
            )
            cards.append(f"""
              <g>
                <rect x="{x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="24" fill="#0D1A33" stroke="#F5B700" stroke-width="4"/>
                <rect x="{x}" y="{card_y}" width="{card_w}" height="72" rx="24" fill="#F5B700"/>
                <rect x="{x}" y="{card_y + 50}" width="{card_w}" height="22" fill="#F5B700"/>
                <text x="{x + card_w//2}" y="{card_y + 48}" text-anchor="middle" fill="#070B18" font-family="Hind" font-size="22" font-weight="800" letter-spacing="1">{label}</text>
                <g transform="translate({x + card_w//2}, {card_y + 98})">
                  <circle r="26" fill="#FF4D5A"/>
                  <polygon points="-9,-11 -9,11 12,0" fill="white"/>
                </g>
                {title_svg}
                <text x="{x + card_w//2}" y="{card_y + 225}" text-anchor="middle" fill="#F5B700" font-family="Hind" font-size="18" font-weight="600">Description में Link देखें 👇</text>
                <text x="{x + card_w//2}" y="{card_y + 255}" text-anchor="middle" fill="#64748B" font-family="Hind" font-size="13" font-weight="600">youtube.com/watch?v={vid}</text>
                <!-- Thumbnail hint thumbnail icon -->
                <rect x="{x + 18}" y="{card_y + 78}" width="56" height="56" rx="12" fill="rgba(245,183,0,0.18)" stroke="#F5B700" stroke-width="1.5"/>
                <text x="{x + 46}" y="{card_y + 112}" text-anchor="middle" fill="#F5B700" font-family="Hind" font-size="24">▶</text>
              </g>
            """)
        hero_svg = f"""
          <g opacity="{enter:.2f}">
            {''.join(cards)}
            <text x="{cx}" y="{card_y + card_h + 48}" text-anchor="middle" fill="#22D3A6" font-family="Hind" font-size="{22 if is_short else 22}" font-weight="700">👆 Description में Link पर Click करें — अगले Video पर जाएं</text>
            <rect x="{cx - 340}" y="{card_y + card_h + 78}" width="680" height="52" rx="26" fill="#F5B700"/>
            <text x="{cx}" y="{card_y + card_h + 110}" text-anchor="middle" fill="#070B18" font-family="Hind" font-size="22" font-weight="800">🔔 Deep Explains Subscribe करें</text>
          </g>
        """

    # Kinetic Hindi karaoke subtitle box (gold word-by-word highlight!)
    raw_cap, chunk_prog = _active_caption_chunk_with_progress(scene, progress)
    cap_text = _clean_svg_text(raw_cap)
    cap_lines = _wrap_hindi(cap_text, 28 if is_short else 52)[:2]
    cap_box_w = width - (120 if is_short else 260)
    cap_box_h = 165 if len(cap_lines) > 1 else 118
    cap_x = cx - cap_box_w // 2
    cap_text_svg = _render_karaoke_caption_lines(cap_lines, chunk_prog, cx, caption_y, is_short)

    # Subtle cinematic editorial camera push-in (locked to shared animation/reading clock so PNG cache stays tiny!)
    eff_prog = max(0.0, min(1.0, (eff_local_t / scene_dur) if in_anim else (round(progress * 3.0) / 3.0)))
    cam_scale = 1.0 + 0.022 * eff_prog

    # Audio-matched photorealistic editorial scene visual (EVERY scene gets a crisp matched image!)
    bg_photo_svg = ""
    featured_photo_svg = ""
    clip_defs_svg = ""
    if include_photos:
        scene_imgs = select_scene_image_paths(episode, scenes)
        scene_img_path = scene_imgs[scene_idx] if scene_idx < len(scene_imgs) else None
        scene_img_uri = image_file_to_data_uri(str(scene_img_path)) if scene_img_path else ""
        if scene_img_uri:
            # 1. Full-bleed atmospheric photo canvas with Ken Burns zoom
            bg_photo_svg = (
                f'<g transform="translate({cx},{height // 2}) scale({cam_scale + 0.03:.4f}) '
                f'translate({-cx},{-(height // 2)})">'
                f'<image href="{scene_img_uri}" x="0" y="0" width="{width}" height="{height}" '
                f'preserveAspectRatio="xMidYMid slice" opacity="{0.44 if is_short else 0.56}"/>'
                "</g>"
            )
            # 2. On 9:16 Shorts, ALSO show a crisp full-clarity framed editorial visual card cleanly
            # in the lower-mid composition (below hero content, above subtitles — zero overlap!)
            if is_short:
                if layout == "shock_hero":
                    fy, fh = 1045, 390
                elif layout == "stamp_alert":
                    fy, fh = 1125, 325
                elif layout == "comparison_cards":
                    fy, fh = 1125, 325
                elif layout == "split_bars":
                    n_bars = min(3, len(scene.get("bars", [])))
                    fy, fh = (1115, 335) if n_bars <= 2 else (1315, 150)
                else:
                    fy, fh = 0, 0
                if fh >= 150:
                    fw = 900
                    fx = cx - fw // 2
                    clip_defs_svg = (
                        f'<clipPath id="scenePhotoClip">'
                        f'<rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="28"/>'
                        "</clipPath>"
                    )
                    featured_photo_svg = f"""
                      <g opacity="{min(1.0, enter + 0.15):.2f}">
                        <rect x="{fx - 3}" y="{fy - 3}" width="{fw + 6}" height="{fh + 6}" rx="31" fill="rgba(5,8,20,0.65)" stroke="{acc_fg}" stroke-width="3.5" stroke-opacity="0.85"/>
                        <image href="{scene_img_uri}" x="{fx}" y="{fy}" width="{fw}" height="{fh}" preserveAspectRatio="xMidYMid slice" clip-path="url(#scenePhotoClip)" opacity="0.96"/>
                        <rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="28" fill="url(#cardShade)" pointer-events="none"/>
                      </g>
                    """

    base_bg_rect = (
        f'<rect width="{width}" height="{height}" fill="url(#bgGrad)"/>'
        f"{bg_photo_svg}"
        f'<rect width="{width}" height="{height}" fill="url(#photoScrim)"/>'
        if include_photos
        else ""
    )

    # Scene beat dots
    dots_svg = ""
    dot_gap = 28
    dots_start = cx - ((len(scenes) - 1) * dot_gap) // 2
    for di in range(len(scenes)):
        fill = "#F5B700" if di == scene_idx else ("#22D3A6" if di < scene_idx else "#334155")
        r = 9 if di == scene_idx else 6
        dots_svg += f'<circle cx="{dots_start + di*dot_gap}" cy="{badge_y - 78}" r="{r}" fill="{fill}"/>'

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#050814"/>
      <stop offset="55%" stop-color="#0D1631"/>
      <stop offset="100%" stop-color="#1A0F2C"/>
    </linearGradient>
    <linearGradient id="photoScrim" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#050814" stop-opacity="0.82"/>
      <stop offset="45%" stop-color="#070C1B" stop-opacity="0.58"/>
      <stop offset="100%" stop-color="#050814" stop-opacity="0.88"/>
    </linearGradient>
    <linearGradient id="cardShade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#000000" stop-opacity="0.06"/>
      <stop offset="100%" stop-color="#050814" stop-opacity="0.34"/>
    </linearGradient>
    <radialGradient id="spot" cx="50%" cy="38%" r="55%">
      <stop offset="0%" stop-color="{acc_fg}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{acc_fg}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="vignette" cx="50%" cy="48%" r="72%">
      <stop offset="58%" stop-color="#000000" stop-opacity="0"/>
      <stop offset="100%" stop-color="#02040A" stop-opacity="0.68"/>
    </radialGradient>
    {clip_defs_svg}
  </defs>

  {base_bg_rect}
  <rect width="{width}" height="{height}" fill="url(#spot)"/>

  <g stroke="#FFFFFF" stroke-opacity="0.035" stroke-width="1.5">
    {''.join(grid_lines)}
  </g>

  <!-- Editorial documentary depth vignette -->
  <rect width="{width}" height="{height}" fill="url(#vignette)"/>

  <!-- Top progress bar -->
  <rect x="0" y="0" width="{width}" height="12" fill="rgba(255,255,255,0.12)"/>
  <rect x="0" y="0" width="{width * overall_pct:.1f}" height="12" fill="{acc_fg}"/>

  <!-- Channel pill & timestamp -->
  <rect x="58" y="64" width="320" height="62" rx="31" fill="rgba(15,23,42,0.88)" stroke="#F5B700" stroke-width="2.5"/>
  <text x="218" y="105" text-anchor="middle" fill="#F5B700" font-family="Hind" font-size="28" font-weight="700" letter-spacing="2">DEEP EXPLAINS</text>

  <rect x="{width - 230}" y="64" width="172" height="62" rx="31" fill="rgba(15,23,42,0.75)"/>
  <text x="{width - 144}" y="105" text-anchor="middle" fill="#CBD5E1" font-family="Hind" font-size="26" font-weight="600">{eff_t_display:04.1f}s</text>

  <g transform="translate({cx},{height // 2}) scale({cam_scale:.4f}) translate({-cx},{-(height // 2)}) translate({shake_x:.1f},{shake_y:.1f})">
    {dots_svg}

    <!-- Scene badge -->
    <rect x="{cx - badge_w//2}" y="{badge_y - 42}" width="{badge_w}" height="68" rx="34" fill="{acc_bg}" stroke="{acc_fg}" stroke-width="3"/>
    <text x="{cx}" y="{badge_y + 3}" text-anchor="middle" fill="{acc_soft}" font-family="Hind" font-size="30" font-weight="700" letter-spacing="2">{badge_txt}</text>

    <!-- Headline -->
    {''.join(head_svg_parts)}

    <!-- Hero visual -->
    {hero_svg}

    <!-- Audio-matched editorial visual frame -->
    {featured_photo_svg}
  </g>

  <!-- Kinetic Hindi karaoke subtitle bar -->
  <rect x="{cap_x}" y="{caption_y}" width="{cap_box_w}" height="{cap_box_h}" rx="26" fill="rgba(6,10,23,0.94)" stroke="#F5B700" stroke-width="3"/>
  {cap_text_svg}

  <!-- Subtle educational footer -->
  <text x="{cx}" y="{footer_y}" text-anchor="middle" fill="#94A3B8" font-family="Hind" font-size="{24 if is_short else 22}" font-weight="600">Educational illustration only · Not personal financial advice</text>
</svg>
"""


def render_thumbnail_png(svg_string: str, output_png: Path) -> Path:
    """Render SVG thumbnail to crisp 1280x720 PNG using resvg-py + bundled Hind fonts."""
    import resvg_py  # type: ignore

    svg_fixed = (
        svg_string.replace("Noto Sans Devanagari, Hind, Inter, sans-serif", "Hind")
        .replace("Noto Sans Devanagari, Inter, sans-serif", "Hind")
        .replace("Inter, sans-serif", "Hind")
    )
    png_bytes = resvg_py.svg_to_bytes(
        svg_string=svg_fixed,
        font_dirs=[str(FONTS_DIR)],
        font_family="Hind",
    )
    output_png.parent.mkdir(parents=True, exist_ok=True)
    output_png.write_bytes(png_bytes)
    return output_png


def render_broadcast_mp4(
    episode: dict[str, Any],
    output_mp4: Path,
    voiceover_audio: Path | None = None,
    fps: int = 24,
    include_music_bed: bool = True,
    voice_speed: float | None = None,
) -> dict[str, Any]:
    """Render a full 1080x1920 or 1920x1080 H.264/AAC MP4 directly from `episode.json`."""
    ffmpeg_bin = find_ffmpeg_binary()
    if not ffmpeg_bin:
        raise RuntimeError("FFmpeg binary not found (install ffmpeg or `pip install imageio-ffmpeg`).")

    fmt = str(episode.get("format", "short")).lower()
    width, height = (1080, 1920) if fmt == "short" else (1920, 1080)
    scenes = list(episode.get("scenes", []))
    if not scenes:
        raise ValueError("Episode has no scenes to render.")

    # Keep natural neural TTS speed (1.0x) by default — avoids FFmpeg atempo WSOLA metallic artifacts!
    # Per-scene expressive pace is controlled natively inside the neural TTS model itself.
    effective_voice_speed = voice_speed if voice_speed is not None else 1.0
    effective_voice_speed = max(0.85, min(1.5, float(effective_voice_speed)))

    target_dur = max(float(s.get("end", 0.0)) for s in scenes)
    used_exact_scene_timing = False
    if voiceover_audio and voiceover_audio.exists():
        timing_candidate = voiceover_audio.parent / "scene_timing.json"
        if abs(effective_voice_speed - 1.0) <= 0.01:
            exact = apply_scene_timing_json(scenes, timing_candidate)
            if exact is not None:
                scenes, target_dur = exact
                used_exact_scene_timing = True
        if not used_exact_scene_timing:
            probed = probe_media_duration(voiceover_audio, ffmpeg_bin=ffmpeg_bin)
            if probed and probed > 1.0:
                paced_dur = probed / effective_voice_speed
                target_dur = round(paced_dur + 0.6, 2)
                scenes = retime_scenes_to_duration(scenes, target_dur)

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    video_only = output_mp4.parent / f"_{output_mp4.stem}_video.mp4"
    music_wav = output_mp4.parent / f"_{output_mp4.stem}_music.wav"
    sfx_wav = output_mp4.parent / f"_{output_mp4.stem}_sfx.wav"
    bg_cache_dir = output_mp4.parent / f"_{output_mp4.stem}_bgs"
    bg_cache_dir.mkdir(parents=True, exist_ok=True)

    # Pre-bake ONE Pillow photo canvas per scene (25x faster than decoding base64 JPEGs inside SVG!)
    is_short = height > width
    accent_hex_map = {"danger": "#FF4D5A", "safe": "#22D3A6", "gold": "#F5B700"}
    scene_imgs = select_scene_image_paths(episode, scenes)
    scene_bg_paths: list[str | None] = []
    use_pillow_composite = False
    try:
        __import__("PIL")
        for si, (sc, img_p) in enumerate(zip(scenes, scene_imgs)):
            if img_p and img_p.exists():
                acc_hex = accent_hex_map.get(str(sc.get("accent", "danger")), "#FF4D5A")
                bg_out = bg_cache_dir / f"scene_{si:02d}.jpg"
                _bake_scene_photo_canvas(
                    photo_path=img_p,
                    width=width,
                    height=height,
                    layout=str(sc.get("layout", "shock_hero")),
                    acc_hex=acc_hex,
                    is_short=is_short,
                    n_bars=min(3, len(sc.get("bars", []))),
                    out_png=bg_out,
                )
                scene_bg_paths.append(str(bg_out))
            else:
                scene_bg_paths.append(None)
        use_pillow_composite = any(scene_bg_paths)
    except Exception:
        use_pillow_composite = False
        scene_bg_paths = [None] * len(scenes)

    total_frames = max(1, int(round(target_dur * fps)))

    # Step 1: Collect unique SVGs across the timeline (huge speedup on static reading holds!)
    frame_keys: list[str] = []
    unique_tasks: dict[str, tuple[str, str | None]] = {}
    svg_cache: dict[tuple, str] = {}
    for fi in range(total_frames):
        t = fi / fps
        # Determine active scene index for pre-baked photo backdrop
        s_idx = len(scenes) - 1
        for i, s in enumerate(scenes):
            if float(s["start"]) <= t < float(s["end"]):
                s_idx = i
                break
        bg_str = scene_bg_paths[s_idx] if use_pillow_composite else None
        # Ken Burns: how far through this scene are we, and which way should the camera drift?
        sc = scenes[s_idx] if scenes else {"start": 0.0, "end": max(target_dur, 0.001)}
        span = max(0.001, float(sc.get("end", target_dur)) - float(sc.get("start", 0.0)))
        progress = max(0.0, min(1.0, (t - float(sc.get("start", 0.0))) / span))
        direction = 1 if s_idx % 2 == 0 else -1
        # render_frame_svg snaps settled holds to 2-second buckets and animation windows to 12Hz steps,
        # so generating the SVG for all 24 (or 12) frames in a bucket produces identical strings at
        # full cost. Bucket by the same rule and generate once per bucket; the representative timestamp
        # is the bucket start, which is exactly the `t` the SVG itself would quantize to.
        _start = float(sc.get("start", 0.0))
        _local = max(0.0, t - _start)
        if _local <= anim_window_seconds(str(sc.get("layout", "shock_hero"))):
            _bucket = ("a", s_idx, round(_local * 12.0))
            _bucket_t = _start + round(_local * 12.0) / 12.0
        else:
            _bucket = ("h", s_idx, int(t // 2))
            _bucket_t = float(int(t // 2) * 2)
        svg = svg_cache.get(_bucket)
        if svg is None:
            svg = render_frame_svg(
                episode, scenes, _bucket_t, target_dur, width, height,
                include_photos=not use_pillow_composite,
            )
            svg_cache[_bucket] = svg
        # Crop progress follows the bucket too, so every frame in a bucket shares one composite.
        progress = max(0.0, min(1.0, (_bucket_t - _start) / span))
        # The overlay itself changes with time (captions), so progress must be part of the key or
        # every frame would reuse the first crop. But it must be QUANTIZED progress: render_frame_svg
        # already snaps settled holds to 2-second steps, and hashing raw progress (:.3f) made every
        # single frame unique anyway - 15,840 full-HD composites for an 11-minute Long, all held in RAM,
        # which is why Long renders ran 80+ minutes and died with the runner. Rounding to 1% steps
        # (one Ken Burns jump of <0.1% zoom roughly once a second - invisible) lets identical holds
        # actually share one rendered frame.
        q_progress = round(progress + 1e-9, 2)
        key = hashlib.sha1(
            f"{bg_str or ''}|{direction}|{q_progress:.2f}|{svg}".encode("utf-8")
        ).hexdigest()
        frame_keys.append(key)
        if key not in unique_tasks:
            unique_tasks[key] = (svg, bg_str, q_progress, direction, width, height)

    # Step 2: Render all unique frames in parallel across CPU cores!
    keys_list = list(unique_tasks.keys())
    tasks_list = [unique_tasks[k] for k in keys_list]
    workers = max(1, min(os.cpu_count() or 1, 4))
    frame_cache: dict[str, bytes] = {}
    if workers > 1 and len(tasks_list) > 8:
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for k, frame_bytes in zip(keys_list, ex.map(_render_composite_worker, tasks_list, chunksize=4)):
                frame_cache[k] = frame_bytes
    else:
        for k, task in zip(keys_list, tasks_list):
            frame_cache[k] = _render_composite_worker(task)

    # Step 3: Stream cached full-HD frames straight into FFmpeg stdin
    in_codec = "mjpeg" if use_pillow_composite else "png"
    encode_cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        in_codec,
        "-r",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(video_only),
    ]
    proc = subprocess.Popen(
        encode_cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    assert proc.stdin is not None

    try:
        for key in frame_keys:
            proc.stdin.write(frame_cache[key])
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
    err = proc.stderr.read() if proc.stderr else b""
    proc.wait()
    shutil.rmtree(bg_cache_dir, ignore_errors=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg video encoding failed:\n{err.decode('utf-8', errors='replace')[-1500:]}")

    # Step 4: Generate separate 48kHz royalty-free music bed & foley SFX stems (cinematic-skill)
    if include_music_bed:
        generate_music_and_sfx_stems(
            episode={"scenes": scenes},
            music_wav=music_wav,
            sfx_wav=sfx_wav,
            total_duration=target_dur,
        )

    tempo_filter = f"atempo={effective_voice_speed:.3f}," if abs(effective_voice_speed - 1.0) > 0.01 else ""

    # Step 5: Broadcast 3-stem audio mix (Human Podcast Vocal Mastering + Sidechain Ducking + -14 LUFS)
    if voiceover_audio and voiceover_audio.exists() and include_music_bed and music_wav.exists() and sfx_wav.exists():
        filter_complex = (
            f"[1:a]{tempo_filter}{HUMAN_VOCAL_MASTER_FILTER},"
            "aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vox_mix][vox_sc];"
            "[2:a]aformat=sample_rates=48000:channel_layouts=stereo,"
            "equalizer=f=2400:t=q:w=1.4:g=-4.5,volume=0.82[mus_eq];"
            "[mus_eq][vox_sc]sidechaincompress=threshold=0.025:ratio=4.0:attack=25:release=320:makeup=1[mus_duck];"
            "[3:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.72[sfx];"
            "[vox_mix][mus_duck][sfx]amix=inputs=3:duration=longest:dropout_transition=2:normalize=0,"
            "alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=7[aout]"
        )
        mux_cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_only),
            "-i",
            str(voiceover_audio),
            "-i",
            str(music_wav),
            "-i",
            str(sfx_wav),
            "-filter_complex",
            filter_complex,
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_mp4),
        ]
    elif voiceover_audio and voiceover_audio.exists():
        mux_cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_only),
            "-i",
            str(voiceover_audio),
            "-c:v",
            "copy",
            "-af",
            f"{tempo_filter}{HUMAN_VOCAL_MASTER_FILTER},loudnorm=I=-14:TP=-1.5:LRA=7",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_mp4),
        ]
    elif include_music_bed and music_wav.exists() and sfx_wav.exists():
        mux_cmd = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(video_only),
            "-i",
            str(music_wav),
            "-i",
            str(sfx_wav),
            "-filter_complex",
            "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.85[m];"
            "[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.85[s];"
            "[m][s]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=9[aout]",
            "-map",
            "0:v:0",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_mp4),
        ]
    else:
        video_only.replace(output_mp4)
        mux_cmd = []

    if mux_cmd:
        mux_proc = subprocess.run(mux_cmd, capture_output=True, text=True)
        if mux_proc.returncode != 0:
            raise RuntimeError(f"FFmpeg audio mux failed:\n{mux_proc.stderr[-1500:]}")
        video_only.unlink(missing_ok=True)

    music_wav.unlink(missing_ok=True)
    sfx_wav.unlink(missing_ok=True)

    return {
        "output_mp4": str(output_mp4),
        "width": width,
        "height": height,
        "fps": fps,
        "duration_seconds": target_dur,
        "frames_rendered": total_frames,
        "unique_frames_rasterized": len(unique_tasks),
        "has_voiceover": bool(voiceover_audio and voiceover_audio.exists()),
        "exact_scene_timing": used_exact_scene_timing,
        "size_bytes": output_mp4.stat().st_size if output_mp4.exists() else 0,
    }
