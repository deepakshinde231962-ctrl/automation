"""HyperFrames-compatible HTML5 Motion-Graphics Storyboard, Thumbnail & Captions Builder.

Generates deterministic, crisp Hindi Devanagari visuals (zero AI-garbled text!)
for both 9:16 YouTube Shorts (1080x1920) and 16:9 Flagship Long-Form (1920x1080).
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from deep_explains.qc_script import evaluate_episode, normalize_text_for_tts
from deep_explains.scene_visuals import image_file_to_data_uri, select_thumbnail_image_path


def _fmt_srt_time(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hours, rem = divmod(ms, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _fmt_vtt_time(seconds: float) -> str:
    return _fmt_srt_time(seconds).replace(",", ".")


def generate_captions(episode: dict[str, Any]) -> tuple[str, str]:
    """Generate chunked SRT & WebVTT Hindi subtitles from episode scenes."""
    srt_blocks: list[str] = []
    vtt_blocks: list[str] = ["WEBVTT", ""]
    idx = 1

    for scene in episode.get("scenes", []):
        start = float(scene.get("start", 0.0))
        end = float(scene.get("end", start + 4.0))
        narration = str(scene.get("narration", "")).strip()
        if not narration:
            continue

        # Split narration into readable 6-9 word Hindi subtitle chunks
        words = narration.split()
        chunk_size = 7
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
        if not chunks:
            continue

        dur = max(0.5, end - start)
        step = dur / len(chunks)
        for ci, chunk in enumerate(chunks):
            c_start = start + ci * step
            c_end = min(end, start + (ci + 1) * step)
            srt_blocks.append(f"{idx}\n{_fmt_srt_time(c_start)} --> {_fmt_srt_time(c_end)}\n{chunk}\n")
            vtt_blocks.append(f"{_fmt_vtt_time(c_start)} --> {_fmt_vtt_time(c_end)}\n{chunk}\n")
            idx += 1

    return "\n".join(srt_blocks).strip() + "\n", "\n".join(vtt_blocks).strip() + "\n"


def generate_thumbnail_svg(episode: dict[str, Any]) -> str:
    """Generate a high-CTR, mobile-readable 1280x720 SVG thumbnail."""
    thumb = episode.get("thumbnail", {})
    badge_raw = str(thumb.get("badge", "DEEP EXPLAINS"))
    badge = html.escape(badge_raw)
    badge_w = max(340, min(680, len(badge_raw) * 21 + 72))
    badge_cx = 72 + badge_w // 2
    headline = html.escape(str(thumb.get("headline", episode.get("title", "")[:24])))
    subheadline = html.escape(str(thumb.get("subheadline", "")))
    # Metrics arrive as dicts from well-formed specs, but a shorthand string ("FD 7%") crashed the whole
    # render with AttributeError here - the 2026-12-27 Long prepare died exactly like this. Normalize
    # instead of trusting the shape.
    def _metric(v, label, value, tone):
        if isinstance(v, str):
            return {"label": label, "value": v, "tone": tone}
        if isinstance(v, dict):
            return {"label": str(v.get("label", label)), "value": str(v.get("value", value)),
                    "tone": str(v.get("tone", tone))}
        return {"label": label, "value": value, "tone": tone}

    left = _metric(thumb.get("metric_left"), "LOSS", "₹2,100", "danger")
    right = _metric(thumb.get("metric_right"), "REAL VALUE", "₹900", "safe")

    tone_colors = {
        "danger": ("#FF4D5A", "#3B1120"),
        "safe": ("#22D3A6", "#0D2F2A"),
        "gold": ("#F5B700", "#332609"),
    }
    l_fg, l_bg = tone_colors.get(str(left.get("tone", "danger")), tone_colors["danger"])
    r_fg, r_bg = tone_colors.get(str(right.get("tone", "safe")), tone_colors["safe"])

    hero_img = select_thumbnail_image_path(episode)
    hero_uri = image_file_to_data_uri(str(hero_img)) if hero_img else ""
    photo_layer = (
        f'<image href="{hero_uri}" x="0" y="0" width="1280" height="720" '
        'preserveAspectRatio="xMidYMid slice" opacity="0.80"/>'
        if hero_uri
        else ""
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#050814"/>
      <stop offset="60%" stop-color="#0E1733"/>
      <stop offset="100%" stop-color="#1A0E26"/>
    </linearGradient>
    <linearGradient id="photoScrim" x1="0" y1="0" x2="1" y2="0.65">
      <stop offset="0%" stop-color="#050814" stop-opacity="0.86"/>
      <stop offset="52%" stop-color="#070B18" stop-opacity="0.58"/>
      <stop offset="100%" stop-color="#070B18" stop-opacity="0.38"/>
    </linearGradient>
    <radialGradient id="glowDanger" cx="25%" cy="35%" r="50%">
      <stop offset="0%" stop-color="#FF4D5A" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="#FF4D5A" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="glowGold" cx="80%" cy="75%" r="55%">
      <stop offset="0%" stop-color="#F5B700" stop-opacity="0.18"/>
      <stop offset="100%" stop-color="#F5B700" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <rect width="1280" height="720" fill="url(#bg)"/>
  {photo_layer}
  <rect width="1280" height="720" fill="url(#photoScrim)"/>
  <rect width="1280" height="720" fill="url(#glowDanger)"/>
  <rect width="1280" height="720" fill="url(#glowGold)"/>

  <!-- Top badge -->
  <rect x="72" y="54" width="{badge_w}" height="58" rx="14" fill="#FF4D5A"/>
  <text x="{badge_cx}" y="92" text-anchor="middle" fill="#FFFFFF" font-family="Noto Sans Devanagari, Inter, sans-serif" font-size="27" font-weight="900" letter-spacing="2">{badge}</text>

  <!-- Brand watermark top right -->
  <rect x="965" y="54" width="245" height="54" rx="27" fill="rgba(10,16,34,0.88)" stroke="#F5B700" stroke-width="2.5"/>
  <text x="1087" y="90" text-anchor="middle" fill="#F5B700" font-family="Inter, sans-serif" font-size="23" font-weight="800">DEEP EXPLAINS</text>

  <!-- Main bold Hindi headline with depth shadow -->
  <text x="76" y="246" fill="#000000" fill-opacity="0.65" font-family="Noto Sans Devanagari, Hind, Inter, sans-serif" font-size="96" font-weight="900">{headline}</text>
  <text x="72" y="242" fill="#FFFFFF" font-family="Noto Sans Devanagari, Hind, Inter, sans-serif" font-size="96" font-weight="900">{headline}</text>
  <text x="76" y="356" fill="#000000" fill-opacity="0.65" font-family="Noto Sans Devanagari, Hind, Inter, sans-serif" font-size="82" font-weight="900">{subheadline}</text>
  <text x="72" y="352" fill="#F5B700" font-family="Noto Sans Devanagari, Hind, Inter, sans-serif" font-size="82" font-weight="900">{subheadline}</text>

  <!-- Metric cards -->
  <rect x="72" y="428" width="540" height="218" rx="24" fill="{l_bg}" fill-opacity="0.88" stroke="{l_fg}" stroke-width="4.5"/>
  <text x="112" y="488" fill="#E2E8F0" font-family="Inter, sans-serif" font-size="28" font-weight="800" letter-spacing="2">{html.escape(str(left.get('label', '')))}</text>
  <text x="112" y="596" fill="{l_fg}" font-family="Noto Sans Devanagari, Inter, sans-serif" font-size="92" font-weight="900">{html.escape(str(left.get('value', '')))}</text>

  <rect x="668" y="428" width="540" height="218" rx="24" fill="{r_bg}" fill-opacity="0.88" stroke="{r_fg}" stroke-width="4.5"/>
  <text x="708" y="488" fill="#E2E8F0" font-family="Inter, sans-serif" font-size="28" font-weight="800" letter-spacing="2">{html.escape(str(right.get('label', '')))}</text>
  <text x="708" y="596" fill="{r_fg}" font-family="Noto Sans Devanagari, Inter, sans-serif" font-size="92" font-weight="900">{html.escape(str(right.get('value', '')))}</text>

  <!-- Center VS pill -->
  <circle cx="640" cy="537" r="44" fill="#F5B700" stroke="#070B18" stroke-width="8"/>
  <text x="640" y="549" text-anchor="middle" fill="#070B18" font-family="Inter, sans-serif" font-size="32" font-weight="900">VS</text>
</svg>
"""


def generate_hyperframes_player_html(episode: dict[str, Any]) -> str:
    """Generate a self-contained, HyperFrames-compatible animated HTML5/CSS/JS video composition."""
    fmt = str(episode.get("format", "short")).lower()
    is_short = fmt == "short"
    width, height = (1080, 1920) if is_short else (1920, 1080)
    scenes = episode.get("scenes", [])
    total_dur = max((float(s.get("end", 0.0)) for s in scenes), default=30.0)
    ep_json_safe = json.dumps(episode, ensure_ascii=False).replace("</", "<\\/")
    title_esc = html.escape(str(episode.get("title", "Deep Explains Preview")))

    return f"""<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title_esc} — HyperFrames Composition</title>
<style>
  :root {{
    --bg: #070B18;
    --card: #121A33;
    --gold: #F5B700;
    --danger: #FF4D5A;
    --safe: #22D3A6;
    --text: #F8FAFC;
    --muted: #94A3B8;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #03060E;
    color: var(--text);
    font-family: "Noto Sans Devanagari", "Hind", "Inter", system-ui, -apple-system, sans-serif;
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 12px;
    padding: 12px;
  }}
  .stage-shell {{
    position: relative;
    width: {'min(92vw, 390px)' if is_short else 'min(95vw, 880px)'};
    aspect-ratio: {'9 / 16' if is_short else '16 / 9'};
    border-radius: 20px;
    overflow: hidden;
    background: radial-gradient(circle at 20% 20%, #172347 0%, #070B18 65%);
    box-shadow: 0 24px 70px rgba(0, 0, 0, 0.72), 0 0 0 1px rgba(255,255,255,0.09);
  }}
  .grid-overlay {{
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(to right, rgba(255,255,255,0.035) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(255,255,255,0.035) 1px, transparent 1px);
    background-size: 38px 38px;
    pointer-events: none;
  }}
  .top-progress {{
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 5px;
    background: rgba(255,255,255,0.12);
    z-index: 20;
  }}
  .top-progress-fill {{
    height: 100%;
    width: 0%;
    background: linear-gradient(90deg, var(--gold), var(--danger));
    transition: width 0.08s linear;
  }}
  .brand-pill {{
    position: absolute;
    top: 16px;
    left: 16px;
    z-index: 15;
    background: rgba(15, 23, 42, 0.85);
    border: 1px solid rgba(245, 183, 0, 0.55);
    color: var(--gold);
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 1.5px;
    padding: 5px 12px;
    border-radius: 999px;
  }}
  .time-pill {{
    position: absolute;
    top: 16px;
    right: 16px;
    z-index: 15;
    background: rgba(15, 23, 42, 0.75);
    color: var(--muted);
    font-size: 11px;
    font-weight: 700;
    padding: 5px 10px;
    border-radius: 999px;
    font-variant-numeric: tabular-nums;
  }}
  .scene-layer {{
    position: absolute;
    inset: 0;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    padding: {'68px 26px 145px 26px' if is_short else '58px 56px 105px 56px'};
    text-align: center;
    gap: {'18px' if is_short else '16px'};
    transition: opacity 0.25s ease;
  }}
  .badge {{
    display: inline-block;
    padding: 6px 14px;
    border-radius: 999px;
    font-size: {'12px' if is_short else '14px'};
    font-weight: 800;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    background: rgba(255, 77, 90, 0.2);
    border: 1px solid var(--danger);
    color: #FFE4E6;
  }}
  .badge.gold {{ background: rgba(245,183,0,0.2); border-color: var(--gold); color: #FEF3C7; }}
  .badge.safe {{ background: rgba(34,211,166,0.2); border-color: var(--safe); color: #CCFBF1; }}
  .headline {{
    font-size: {'30px' if is_short else '44px'};
    font-weight: 900;
    line-height: 1.22;
    text-shadow: 0 6px 24px rgba(0,0,0,0.6);
  }}
  .subtext {{
    font-size: {'16px' if is_short else '21px'};
    color: #E2E8F0;
    line-height: 1.45;
    max-width: 92%;
  }}
  .counter-box {{
    margin-top: 6px;
    padding: {'18px 24px' if is_short else '20px 36px'};
    border-radius: 18px;
    background: rgba(255, 77, 90, 0.14);
    border: 2px solid var(--danger);
    font-size: {'38px' if is_short else '52px'};
    font-weight: 900;
    color: var(--gold);
    font-variant-numeric: tabular-nums;
    box-shadow: 0 10px 30px rgba(255, 77, 90, 0.22);
  }}
  .bars-wrap {{
    width: 100%;
    max-width: 560px;
    display: flex;
    flex-direction: column;
    gap: 14px;
    text-align: left;
  }}
  .bar-row {{
    background: rgba(18, 26, 51, 0.9);
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 14px;
    padding: 12px 14px;
  }}
  .bar-head {{
    display: flex;
    justify-content: space-between;
    font-size: {'14px' if is_short else '17px'};
    font-weight: 800;
    margin-bottom: 8px;
  }}
  .bar-track {{
    height: 18px;
    background: rgba(255,255,255,0.08);
    border-radius: 999px;
    overflow: hidden;
  }}
  .bar-fill {{
    height: 100%;
    border-radius: 999px;
    transition: width 0.45s cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .bar-fill.danger {{ background: linear-gradient(90deg, #EF4444, #FF4D5A); }}
  .bar-fill.safe {{ background: linear-gradient(90deg, #10B981, #22D3A6); }}
  .stamp {{
    display: inline-block;
    padding: 10px 22px;
    border: 4px solid var(--danger);
    color: var(--danger);
    font-size: {'24px' if is_short else '34px'};
    font-weight: 900;
    letter-spacing: 2px;
    border-radius: 10px;
    transform: rotate(-7deg) scale(1);
    background: rgba(255, 77, 90, 0.12);
    box-shadow: 0 0 28px rgba(255, 77, 90, 0.3);
  }}
  .compare-grid {{
    width: 100%;
    max-width: 660px;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
  }}
  .cmp-card {{
    background: rgba(18, 26, 51, 0.92);
    border-radius: 16px;
    padding: {'16px 12px' if is_short else '22px 18px'};
    border: 2px solid rgba(255,255,255,0.12);
  }}
  .cmp-card.danger {{ border-color: var(--danger); background: rgba(59, 17, 32, 0.65); }}
  .cmp-card.safe {{ border-color: var(--safe); background: rgba(13, 47, 42, 0.65); }}
  .cmp-card.gold {{ border-color: var(--gold); background: rgba(51, 38, 9, 0.65); }}
  .cmp-title {{ font-size: 12px; font-weight: 700; color: var(--muted); }}
  .cmp-big {{ font-size: {'24px' if is_short else '34px'}; font-weight: 900; margin: 8px 0 4px; }}
  .cmp-sub {{ font-size: 12px; color: #E2E8F0; line-height: 1.35; }}
  .checklist {{
    width: 100%;
    max-width: 640px;
    display: flex;
    flex-direction: column;
    gap: 10px;
    text-align: left;
  }}
  .check-item {{
    background: rgba(18, 26, 51, 0.92);
    border-left: 4px solid var(--gold);
    border-radius: 10px;
    padding: 11px 14px;
    font-size: {'14px' if is_short else '18px'};
    font-weight: 700;
    line-height: 1.35;
  }}
  .cta-pill {{
    margin-top: 6px;
    background: linear-gradient(90deg, var(--gold), #F59E0B);
    color: #070B18;
    font-weight: 900;
    font-size: {'14px' if is_short else '17px'};
    padding: 10px 20px;
    border-radius: 999px;
  }}
  .caption-bar {{
    position: absolute;
    left: 16px;
    right: 16px;
    bottom: {'44px' if is_short else '24px'};
    z-index: 16;
    background: rgba(7, 11, 24, 0.88);
    border: 1px solid rgba(245, 183, 0, 0.45);
    border-radius: 12px;
    padding: 10px 14px;
    text-align: center;
    font-size: {'15px' if is_short else '19px'};
    font-weight: 800;
    color: #FFFFFF;
    line-height: 1.35;
  }}
  .footer-note {{
    position: absolute;
    left: 16px;
    right: 16px;
    bottom: 12px;
    z-index: 16;
    text-align: center;
    font-size: 10px;
    color: rgba(148, 163, 184, 0.78);
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: center;
    gap: 10px;
    background: #0F172A;
    border: 1px solid rgba(255,255,255,0.1);
    border-radius: 14px;
    padding: 10px 14px;
    width: {'min(92vw, 390px)' if is_short else 'min(95vw, 880px)'};
  }}
  .controls button {{
    background: var(--gold);
    color: #070B18;
    border: none;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 800;
    cursor: pointer;
    font-size: 13px;
  }}
  .controls button.secondary {{
    background: #1E293B;
    color: #E2E8F0;
  }}
  .controls input[type="range"] {{
    flex: 1;
    min-width: 140px;
    accent-color: var(--gold);
  }}
</style>
</head>
<body>
  <div class="stage-shell" id="stage" data-width="{width}" data-height="{height}" data-duration="{total_dur}">
    <div class="grid-overlay"></div>
    <div class="top-progress"><div class="top-progress-fill" id="progressFill"></div></div>
    <div class="brand-pill">DEEP EXPLAINS</div>
    <div class="time-pill" id="timeLabel">0.0s / {total_dur:.1f}s</div>
    <div class="scene-layer" id="sceneLayer"></div>
    <div class="caption-bar" id="captionBar"></div>
    <div class="footer-note">Educational math illustration only · Not personal financial advice</div>
  </div>

  <div class="controls" id="controlsBar">
    <button id="playBtn">▶ Play</button>
    <button class="secondary" id="restartBtn">↺ Restart</button>
    <input type="range" id="scrubber" min="0" max="{total_dur}" step="0.1" value="0" />
  </div>

<script>
const EPISODE = {ep_json_safe};
const TOTAL_DUR = {total_dur};
let currentTime = 0;
let playing = false;
let lastFrameTs = null;
let lastSceneId = null;

function esc(s) {{
  return String(s ?? '').replace(/[&<>"]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
}}

function findScene(t) {{
  const scenes = EPISODE.scenes || [];
  for (const s of scenes) {{
    if (t >= s.start && t < s.end) return s;
  }}
  return scenes[scenes.length - 1] || null;
}}

function renderScene(scene, t) {{
  if (!scene) return;
  const layer = document.getElementById('sceneLayer');
  const captionBar = document.getElementById('captionBar');
  const localT = Math.max(0, t - scene.start);
  const sceneDur = Math.max(0.1, scene.end - scene.start);
  const progress = Math.min(1, localT / sceneDur);

  captionBar.textContent = scene.caption || scene.narration || '';

  const accent = scene.accent || 'danger';
  let bodyHtml = `<div class="badge ${{esc(accent)}}">${{esc(scene.badge || '')}}</div>`;
  bodyHtml += `<div class="headline">${{esc(scene.headline || '')}}</div>`;

  if (scene.layout === 'shock_hero') {{
    const fromVal = Number(scene.counter_from ?? 60000);
    const toVal = Number(scene.counter_to ?? 59100);
    const eased = Math.min(1, progress * 1.6);
    const val = Math.round(fromVal + (toVal - fromVal) * eased);
    bodyHtml += `<div class="subtext">${{esc(scene.subtext || '')}}</div>`;
    bodyHtml += `<div class="counter-box">₹${{val.toLocaleString('en-IN')}}</div>`;
  }} else if (scene.layout === 'split_bars') {{
    bodyHtml += `<div class="bars-wrap">`;
    for (const bar of (scene.bars || [])) {{
      const pct = Math.round((bar.percent || 50) * Math.min(1, progress * 2.2));
      bodyHtml += `
        <div class="bar-row">
          <div class="bar-head"><span>${{esc(bar.label)}}</span><span>${{esc(bar.value)}}</span></div>
          <div class="bar-track"><div class="bar-fill ${{esc(bar.tone || 'danger')}}" style="width:${{pct}}%"></div></div>
        </div>`;
    }}
    bodyHtml += `</div>`;
  }} else if (scene.layout === 'stamp_alert') {{
    const scale = progress < 0.2 ? 1.4 - progress * 2 : 1;
    bodyHtml += `<div class="stamp" style="transform: rotate(-6deg) scale(${{scale.toFixed(2)}})">${{esc(scene.stamp || 'ALERT')}}</div>`;
    bodyHtml += `<div class="subtext">${{esc(scene.subtext || '')}}</div>`;
  }} else if (scene.layout === 'comparison_cards') {{
    const L = scene.left || {{}};
    const R = scene.right || {{}};
    bodyHtml += `
      <div class="compare-grid">
        <div class="cmp-card ${{esc(L.tone || 'danger')}}">
          <div class="cmp-title">${{esc(L.title)}}</div>
          <div class="cmp-big">${{esc(L.big)}}</div>
          <div class="cmp-sub">${{esc(L.sub)}}</div>
        </div>
        <div class="cmp-card ${{esc(R.tone || 'safe')}}">
          <div class="cmp-title">${{esc(R.title)}}</div>
          <div class="cmp-big">${{esc(R.big)}}</div>
          <div class="cmp-sub">${{esc(R.sub)}}</div>
        </div>
      </div>`;
  }} else if (scene.layout === 'checklist_cta') {{
    bodyHtml += `<div class="checklist">`;
    const items = scene.items || [];
    items.forEach((item, idx) => {{
      const visible = progress >= (idx * 0.18);
      bodyHtml += `<div class="check-item" style="opacity:${{visible ? 1 : 0.2}}">${{esc(item)}}</div>`;
    }});
    bodyHtml += `</div>`;
    if (scene.cta) {{
      bodyHtml += `<div class="cta-pill">${{esc(scene.cta)}}</div>`;
    }}
  }} else {{
    bodyHtml += `<div class="subtext">${{esc(scene.subtext || scene.narration || '')}}</div>`;
  }}

  layer.innerHTML = bodyHtml;
  lastSceneId = scene.id;
}}

function seekTo(t) {{
  currentTime = Math.max(0, Math.min(TOTAL_DUR, Number(t) || 0));
  document.getElementById('scrubber').value = currentTime.toFixed(1);
  document.getElementById('timeLabel').textContent = `${{currentTime.toFixed(1)}}s / ${{TOTAL_DUR.toFixed(1)}}s`;
  document.getElementById('progressFill').style.width = `${{(currentTime / TOTAL_DUR) * 100}}%`;
  renderScene(findScene(currentTime), currentTime);
}}

// Deterministic seek API for HyperFrames / Playwright frame-by-frame MP4 rendering
window.__HYPERFRAMES_SEEK__ = function(t) {{
  playing = false;
  document.getElementById('controlsBar').style.display = 'none';
  seekTo(t);
}};

function tick(ts) {{
  if (!playing) return;
  if (lastFrameTs === null) lastFrameTs = ts;
  const dt = (ts - lastFrameTs) / 1000;
  lastFrameTs = ts;
  currentTime += dt;
  if (currentTime >= TOTAL_DUR) {{
    currentTime = 0;
  }}
  seekTo(currentTime);
  requestAnimationFrame(tick);
}}

document.getElementById('playBtn').addEventListener('click', () => {{
  playing = !playing;
  lastFrameTs = null;
  document.getElementById('playBtn').textContent = playing ? '⏸ Pause' : '▶ Play';
  if (playing) requestAnimationFrame(tick);
}});
document.getElementById('restartBtn').addEventListener('click', () => {{
  seekTo(0);
}});
document.getElementById('scrubber').addEventListener('input', (e) => {{
  seekTo(e.target.value);
}});

seekTo(0);
</script>
</body>
</html>
"""


def build_episode_package(episode_dir: Path, output_root: Path | None = None) -> dict[str, Any]:
    """Build complete storyboard HTML, SVG thumbnail, SRT/VTT captions, SEO metadata & QC report."""
    episode_json = episode_dir / "episode.json"
    if not episode_json.exists():
        raise FileNotFoundError(f"Missing episode.json in {episode_dir}")

    episode = json.loads(episode_json.read_text(encoding="utf-8"))
    episode_id = str(episode["episode_id"])
    base_out = output_root or (episode_dir.parent.parent / "output")
    build_dir = base_out / episode_id
    build_dir.mkdir(parents=True, exist_ok=True)

    # 1. Automated QC report
    qc = evaluate_episode(episode)
    qc_path = build_dir / "qc_report.json"
    qc_path.write_text(json.dumps(qc.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 2. Captions (SRT & VTT)
    srt_text, vtt_text = generate_captions(episode)
    srt_path = build_dir / "captions.srt"
    vtt_path = build_dir / "captions.vtt"
    srt_path.write_text(srt_text, encoding="utf-8")
    vtt_path.write_text(vtt_text, encoding="utf-8")

    # 3. High-CTR SVG Thumbnail
    thumb_svg = generate_thumbnail_svg(episode)
    thumb_path = build_dir / "thumbnail.svg"
    thumb_path.write_text(thumb_svg, encoding="utf-8")

    # 4. HyperFrames-compatible animated HTML5 player
    player_html = generate_hyperframes_player_html(episode)
    player_path = build_dir / "player.html"
    player_path.write_text(player_html, encoding="utf-8")

    # 5. Pronunciation-normalized narration text
    raw_narration = "\n\n".join(str(s.get("narration", "")).strip() for s in episode.get("scenes", []))
    norm_narration, fixes = normalize_text_for_tts(raw_narration)
    tts_text_path = build_dir / "narration_tts.txt"
    tts_text_path.write_text(norm_narration + "\n", encoding="utf-8")

    # 6. YouTube SEO metadata bundle
    metadata = {
        "episode_id": episode_id,
        "format": episode.get("format", "short"),
        "aspect_ratio": episode.get("aspect_ratio", "9:16"),
        "title": episode.get("title", ""),
        "ab_title_variants": episode.get("ab_title_variants", []),
        "description": episode.get("description", ""),
        "tags": episode.get("tags", []),
        "pinned_comment": episode.get("pinned_comment", ""),
        "qc_passed": qc.passed,
        "qc_score": qc.score,
        "pronunciation_fixes": fixes,
        "artifacts": {
            "player_html": str(player_path),
            "thumbnail_svg": str(thumb_path),
            "captions_srt": str(srt_path),
            "captions_vtt": str(vtt_path),
            "narration_tts": str(tts_text_path),
            "qc_report": str(qc_path),
        },
    }
    meta_path = build_dir / "metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {
        "episode_id": episode_id,
        "build_dir": str(build_dir),
        "qc": qc.to_dict(),
        "metadata_path": str(meta_path),
        "artifacts": metadata["artifacts"],
    }
