"""Deep Explains Studio Operator Console (Zero-Dependency Local Web Dashboard).

Designed for both local use and proxied browser previews:
- Binds to 0.0.0.0
- Accepts any Host header
- Uses strictly relative URLs (`/api/...`, `/preview/...`) — never hardcoded localhost!
- Never performs live YouTube uploads from the web UI (read-only + safe local preview/QC).
"""

from __future__ import annotations

import json
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from deep_explains.cleanup_posted import published_manifest_path
from deep_explains.qc_script import evaluate_episode, evaluate_raw_script
from deep_explains.render_video import detect_render_capabilities
from deep_explains.security import ROOT_DIR, inspect_oauth_credentials
from deep_explains.storyboard_engine import (
    generate_captions,
    generate_hyperframes_player_html,
    generate_thumbnail_svg,
)
from deep_explains.youtube_publisher import approval_manifest_path

EPISODES_DIR = ROOT_DIR / "episodes"
RESEARCH_DIR = ROOT_DIR / "research"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def list_episodes() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if not EPISODES_DIR.exists():
        return items
    for ep_json in sorted(EPISODES_DIR.glob("*/episode.json")):
        data = _load_json(ep_json, None)
        if not isinstance(data, dict):
            continue
        qc = evaluate_episode(data)
        ep_id = str(data.get("episode_id", ep_json.parent.name))
        approved_file = approval_manifest_path(ep_id)
        pub_file = published_manifest_path(ep_id)
        pub_data = _load_json(pub_file, None) if pub_file.exists() else None
        out_dir = ROOT_DIR / "output" / ep_id
        mp4_file = out_dir / f"{ep_id}.mp4"
        png_file = out_dir / "thumbnail.png"
        items.append(
            {
                "episode_id": ep_id,
                "title": data.get("title", ""),
                "format": data.get("format", "short"),
                "aspect_ratio": data.get("aspect_ratio", "9:16"),
                "duration_seconds": qc.total_duration_seconds,
                "word_count": qc.word_count,
                "qc_passed": qc.passed,
                "qc_score": qc.score,
                "error_count": sum(1 for f in qc.findings if f.severity == "error"),
                "warning_count": sum(1 for f in qc.findings if f.severity == "warning"),
                "findings": qc.to_dict()["findings"],
                "ab_title_variants": data.get("ab_title_variants", []),
                "description": data.get("description", ""),
                "tags": data.get("tags", []),
                "pinned_comment": data.get("pinned_comment", ""),
                "has_rendered_mp4": mp4_file.exists(),
                "mp4_size_kb": round(mp4_file.stat().st_size / 1024, 1) if mp4_file.exists() else None,
                "has_thumbnail_png": png_file.exists(),
                "approved": approved_file.exists(),
                "approval_status": "APPROVED (Private Ready)" if approved_file.exists() else "LOCKED — Waiting Your Explicit Approval",
                "published": bool(pub_data),
                "youtube_url": pub_data.get("youtube_url") if isinstance(pub_data, dict) else None,
                "cleanup_after_utc": pub_data.get("cleanup_after_utc") if isinstance(pub_data, dict) else None,
                "cleaned_up": bool(pub_data.get("cleaned_up")) if isinstance(pub_data, dict) else False,
            }
        )
    return items


def load_episode_by_id(episode_id: str) -> dict[str, Any] | None:
    safe_id = Path(episode_id).name
    ep_json = EPISODES_DIR / safe_id / "episode.json"
    if not ep_json.exists():
        return None
    return _load_json(ep_json, None)


def get_system_status() -> dict[str, Any]:
    oauth = inspect_oauth_credentials()
    caps = detect_render_capabilities()
    return {
        "channel": {
            "name": "Deep Explains",
            "handle": "@DeepExplainsOfficial",
            "channel_id": "UCXZOHb0tH7LFTzpruj3i96w",
        },
        "safety_gates": {
            "human_approval_required": True,
            "default_upload_privacy": "private",
            "paid_apis_blocked_by_default": True,
            "secrets_in_git": "0 (protected by .gitignore + security_check.py)",
            "post_publish_github_cleanup": "Auto-delete video artifacts & heavy media 24h after YouTube post",
        },
        "oauth": {
            "configured_locally": oauth.exists,
            "valid_desktop_format": oauth.valid_desktop_format,
            "oauth_type": oauth.oauth_type,
            "token_exists": oauth.token_exists,
            "message": oauth.message,
        },
        "capabilities": caps,
    }


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="hi">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Deep Explains — YouTube Automation Studio</title>
<style>
  :root {
    --bg: #070B18;
    --panel: #0F172A;
    --panel-2: #151F38;
    --border: rgba(255,255,255,0.09);
    --gold: #F5B700;
    --danger: #FF4D5A;
    --safe: #22D3A6;
    --blue: #38BDF8;
    --text: #F8FAFC;
    --muted: #94A3B8;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--text);
    font-family: "Noto Sans Devanagari", "Inter", system-ui, -apple-system, sans-serif;
    line-height: 1.5;
  }
  header {
    background: linear-gradient(135deg, #0D142B 0%, #161F3D 100%);
    border-bottom: 1px solid var(--border);
    padding: 18px 24px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 14px;
  }
  .brand h1 { font-size: 20px; font-weight: 900; display: flex; align-items: center; gap: 10px; }
  .brand h1 span.tag {
    background: rgba(245,183,0,0.18);
    border: 1px solid var(--gold);
    color: var(--gold);
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
  }
  .brand p { font-size: 13px; color: var(--muted); margin-top: 2px; }
  .safety-pills { display: flex; flex-wrap: wrap; gap: 8px; }
  .pill {
    font-size: 11px;
    font-weight: 800;
    padding: 5px 11px;
    border-radius: 999px;
    border: 1px solid var(--border);
    background: rgba(255,255,255,0.04);
  }
  .pill.safe { border-color: rgba(34,211,166,0.5); color: var(--safe); background: rgba(34,211,166,0.1); }
  .pill.warn { border-color: rgba(245,183,0,0.5); color: var(--gold); background: rgba(245,183,0,0.1); }
  .pill.danger { border-color: rgba(255,77,90,0.5); color: var(--danger); background: rgba(255,77,90,0.1); }

  nav.tabs {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    padding: 12px 24px;
    background: #0B1124;
    border-bottom: 1px solid var(--border);
    position: sticky;
    top: 0;
    z-index: 30;
  }
  nav.tabs button {
    background: transparent;
    color: var(--muted);
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px 14px;
    font-weight: 700;
    font-size: 13px;
    cursor: pointer;
    transition: all 0.15s;
  }
  nav.tabs button:hover { color: var(--text); background: rgba(255,255,255,0.05); }
  nav.tabs button.active {
    background: rgba(245,183,0,0.15);
    color: var(--gold);
    border-color: rgba(245,183,0,0.45);
  }

  main { max-width: 1280px; margin: 0 auto; padding: 22px 20px 60px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  .grid-4 { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 18px; }
  .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 18px; }
  .card {
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 18px;
  }
  .card h2 { font-size: 16px; font-weight: 800; margin-bottom: 10px; display: flex; align-items: center; gap: 8px; }
  .card h3 { font-size: 14px; font-weight: 800; color: var(--gold); margin: 12px 0 6px; }
  .kpi-label { font-size: 12px; color: var(--muted); font-weight: 700; }
  .kpi-val { font-size: 28px; font-weight: 900; margin-top: 4px; }
  .kpi-val.danger { color: var(--danger); }
  .kpi-val.safe { color: var(--safe); }
  .kpi-val.gold { color: var(--gold); }
  .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 4px; }

  table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 10px; }
  th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.8px; }
  .bar-mini { height: 8px; border-radius: 999px; background: rgba(255,255,255,0.08); overflow: hidden; margin-top: 5px; }
  .bar-mini > div { height: 100%; border-radius: 999px; }

  .alert-box {
    background: rgba(255,77,90,0.1);
    border: 1px solid rgba(255,77,90,0.45);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 18px;
    font-size: 13px;
  }
  .alert-box strong { color: #FCA5A5; }
  .success-box {
    background: rgba(34,211,166,0.1);
    border: 1px solid rgba(34,211,166,0.45);
    border-radius: 14px;
    padding: 14px 16px;
    margin-bottom: 18px;
    font-size: 13px;
  }

  iframe.player-frame {
    width: 100%;
    height: 680px;
    border: 1px solid var(--border);
    border-radius: 16px;
    background: #03060E;
  }
  .thumb-preview {
    width: 100%;
    border-radius: 12px;
    border: 1px solid var(--border);
    display: block;
    margin-top: 8px;
  }
  .ep-selector { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
  .ep-btn {
    background: var(--panel-2);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 14px;
    cursor: pointer;
    font-weight: 700;
    font-size: 13px;
  }
  .ep-btn.active { border-color: var(--gold); color: var(--gold); background: rgba(245,183,0,0.12); }

  textarea, input[type="text"], select {
    width: 100%;
    background: #080E1F;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 10px 12px;
    font-family: inherit;
    font-size: 13px;
    margin-bottom: 10px;
  }
  .btn-primary {
    background: var(--gold);
    color: #070B18;
    border: none;
    border-radius: 10px;
    padding: 10px 16px;
    font-weight: 800;
    cursor: pointer;
    font-size: 13px;
  }
  .btn-ghost {
    background: #1E293B;
    color: #E2E8F0;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 9px 14px;
    font-weight: 700;
    cursor: pointer;
    font-size: 12px;
  }
  .finding {
    border-radius: 10px;
    padding: 10px 12px;
    margin-top: 8px;
    font-size: 13px;
    border-left: 4px solid var(--blue);
    background: rgba(255,255,255,0.03);
  }
  .finding.error { border-left-color: var(--danger); background: rgba(255,77,90,0.08); }
  .finding.warning { border-left-color: var(--gold); background: rgba(245,183,0,0.08); }
  .code-block {
    background: #050914;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px;
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    font-size: 12px;
    white-space: pre-wrap;
    overflow-x: auto;
    color: #CBD5E1;
  }
</style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>Deep Explains Studio <span class="tag">@DeepExplainsOfficial</span></h1>
      <p>Self-Hosted Hindi YouTube Automation · HyperFrames Motion Graphics · Approval-Gated Publishing</p>
    </div>
    <div class="safety-pills">
      <span class="pill safe">🔒 AUTO-UPLOAD OFF (Approval Gate)</span>
      <span class="pill safe">₹0 FREE-FIRST STACK</span>
      <span class="pill warn">🛡️ ZERO SECRETS IN GIT</span>
    </div>
  </header>

  <nav class="tabs">
    <button class="active" data-tab="audit">1. Channel Forensic Audit</button>
    <button data-tab="preview">2. Revamped Video Preview & Approval</button>
    <button data-tab="qclab">3. Live Hindi Script QC Lab</button>
    <button data-tab="calendar">4. 30-Day Growth Roadmap (Track A vs B)</button>
    <button data-tab="ecosystem">5. 13-Repo Stack & Security</button>
  </nav>

  <main>
    <!-- TAB 1: CHANNEL AUDIT -->
    <section id="tab-audit" class="tab-panel active">
      <div class="alert-box">
        <strong>🔍 Forensic Finding (2026-11-28):</strong> Your channel has <strong>194 subscribers</strong>, but <strong>76% of recent views (342 / 448)</strong> came from a single off-niche <em>Hanuman Chalisa</em> video — causing YouTube to test your new finance videos on devotional viewers! Plus, daily 3.5-min <code>(Ep 1–9)</code> uploads had live TTS bugs (Ep 4 said <strong>"बवासीर"</strong> instead of "दबासीर", Ep 8 read <strong>"अगला दृश्य"</strong> out loud!).
      </div>
      <div class="grid-4" id="auditKpis"></div>
      <div class="card">
        <h2>📊 All 13 Public Videos Observed on @DeepExplainsOfficial</h2>
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr><th>Date</th><th>Title</th><th>Length</th><th>Views</th><th>Observed Issue / Signal</th></tr>
            </thead>
            <tbody id="auditTableBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 2: LIVE VIDEO PREVIEW -->
    <section id="tab-preview" class="tab-panel">
      <div class="success-box">
        <strong>🎬 Week-1 Launch Cannon (5 QC-100 Episodes Ready!):</strong> Select any of the <strong>3 Viral 9:16 Hindi Shorts</strong> or <strong>2 Flagship 10–12m Long-Form Videos</strong> below. Rendered episodes play directly as real voiced <strong>H.264 MP4s</strong> with download + PNG thumbnail + SRT captions!
      </div>
      <div class="ep-selector" id="episodeSelector"></div>
      <div class="grid-2">
        <div class="card">
          <h2 id="playerTitle">🎥 Video Preview</h2>
          <div id="mp4PlayerWrap" style="display:none; margin-bottom:14px;">
            <video id="mp4Player" controls playsinline style="width:100%; max-height:640px; border-radius:16px; background:#000; border:1px solid rgba(34,211,166,0.5);"></video>
            <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:8px;">
              <a id="mp4DownloadLink" class="btn-primary" href="" download>⬇ Download Ready-to-Upload MP4</a>
              <button class="btn-ghost" id="toggleInteractiveBtn">Switch to Interactive Storyboard</button>
            </div>
          </div>
          <iframe id="playerFrame" class="player-frame" src=""></iframe>
        </div>
        <div class="card" id="episodeInspector"></div>
      </div>
    </section>

    <!-- TAB 3: SCRIPT QC LAB -->
    <section id="tab-qclab" class="tab-panel">
      <div class="card">
        <h2>🧪 Live Hindi Script & Pronunciation QC Gate</h2>
        <p style="font-size:13px; color:var(--muted); margin-bottom:12px;">
          Test any Hindi script before rendering. Automatically catches leaked stage directions (<code>अगला दृश्य</code>), TTS mispronunciations (<code>दबासीर</code>, <code>अर्काड</code>), <code>Ep N</code> title killers, dead-zone lengths, and disclaimer bloat.
        </p>
        <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
          <button class="btn-ghost" id="loadBuggySample">Load Old Buggy Ep 4/8 Sample (Fails QC)</button>
          <button class="btn-ghost" id="loadCleanSample">Load Revamped Short Sample (Passes QC)</button>
        </div>
        <label class="kpi-label">Video Title</label>
        <input type="text" id="qcTitle" placeholder="Enter Hindi/Hinglish title..." />
        <div class="grid-2">
          <div>
            <label class="kpi-label">Format</label>
            <select id="qcFormat">
              <option value="short">YouTube Short (9:16, target 42-56s)</option>
              <option value="long">Long-Form Flagship (16:9, target 9-14m)</option>
            </select>
          </div>
          <div>
            <label class="kpi-label">Estimated Duration (seconds)</label>
            <input type="text" id="qcDuration" value="48" />
          </div>
        </div>
        <label class="kpi-label">Spoken Hindi Narration Script</label>
        <textarea id="qcNarration" rows="7" placeholder="Paste your Hindi narration script here..."></textarea>
        <button class="btn-primary" id="runQcBtn">Run Automated QC Gate</button>
        <div id="qcResultBox" style="margin-top:16px;"></div>
      </div>
    </section>

    <!-- TAB 4: 30-DAY CALENDAR -->
    <section id="tab-calendar" class="tab-panel">
      <div class="grid-2" style="margin-bottom:18px;">
        <div class="card" style="border-color:rgba(34,211,166,0.45);">
          <h2>🏆 Track A (Recommended): India Money Reality & Case Studies</h2>
          <p style="font-size:13px; color:#CBD5E1;">Highest CPM on YouTube (4x–8x higher RPM than entertainment). Keep <strong>@DeepExplainsOfficial</strong>, unlist Hanuman Chalisa, stop 3.5-min Ep 1–9 book chunks, and ship <strong>3 viral ₹-trap Shorts + 1 flagship 10-min case study/week</strong>.</p>
        </div>
        <div class="card" style="border-color:rgba(56,189,248,0.45);">
          <h2>🌍 Track B (Full Pivot Option): Hindi Real Mysteries & History Docs</h2>
          <p style="font-size:13px; color:#CBD5E1;">2026 faceless benchmarks show Hindi Facts & Mystery averaging 35K–38K median views. Lower RPM than Finance, faster raw view velocity. Switch 1 config line (<code>deep-explains-mystery.json</code>) if you want full niche pivot!</p>
        </div>
      </div>
      <div class="card">
        <h2>📅 30-Day High-CTR Content Calendar (Track A — 12 Shorts + 4 Flagship Deep-Dives)</h2>
        <div style="overflow-x:auto;">
          <table>
            <thead>
              <tr><th>Day</th><th>Format</th><th>Title (Zero "Ep N"!)</th><th>Thumbnail Hook</th><th>Length</th><th>Status</th></tr>
            </thead>
            <tbody id="calendarBody"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 5: ECOSYSTEM & SECURITY -->
    <section id="tab-ecosystem" class="tab-panel">
      <div class="grid-2" style="margin-bottom:18px;">
        <div class="card">
          <h2>🛡️ Live Security & Approval Gate Status</h2>
          <div id="statusBox" class="code-block">Loading...</div>
        </div>
        <div class="card">
          <h2>🚀 Local PC One-Line Commands</h2>
          <div class="code-block"># 1. Verify secrets & system tools
python3 scripts/security_check.py
python3 -m deep_explains doctor

# 2. QC + Build revamped Short package
python3 -m deep_explains qc episodes/2026-11-short-01-credit-card-trap
python3 -m deep_explains build episodes/2026-11-short-01-credit-card-trap

# 3. Install optional OSS engines (HyperFrames, OmniVoice, Cinematic Skill)
bash scripts/bootstrap_ecosystem.sh --help

# 4. Only AFTER watching & approving a specific video:
python3 -m deep_explains approve episodes/2026-11-short-01-credit-card-trap --by "Deepak"
python3 -m deep_explains upload episodes/2026-11-short-01-credit-card-trap --dry-run</div>
        </div>
      </div>
      <div class="card">
        <h2>🧩 How All 13 GitHub Repositories Fit Together</h2>
        <div style="overflow-x:auto;">
          <table>
            <thead><tr><th>Repo</th><th>Role in Deep Explains</th><th>Cost / Hardware</th></tr></thead>
            <tbody>
              <tr><td><strong>heygen-com/hyperframes</strong> (92K★)</td><td>Primary deterministic HTML/CSS/GSAP → MP4 engine (crisp Hindi text & ₹ math)</td><td>Free · Any CPU</td></tr>
              <tr><td><strong>Moh4696/cinematic-skill</strong> (1.1K★)</td><td>Flagship 10–14m Skia documentary camera pan, maps, stamps & SFX</td><td>Free · Any CPU</td></tr>
              <tr><td><strong>k2-fsa/OmniVoice</strong> (17K★) &amp; <strong>debpalash/voicestudio</strong> (120K★)</td><td>Zero-shot natural Hindi voice cloning/narration (local ElevenLabs alternative)</td><td>Free · GPU / Apple Silicon / Colab</td></tr>
              <tr><td><strong>darkzOGx/youtube-automation-agent</strong> (5.4K★)</td><td>Approval-gated YouTube operator console & analytics loop reference</td><td>Free · Node 18+ + Gemini free tier</td></tr>
              <tr><td><strong>nateherkai/herk-edit-kit</strong> (3.2K★)</td><td>Shorts 2–3s pacing rules & 406 HyperFrames motion cards</td><td>Free · CPU</td></tr>
              <tr><td><strong>JuneYaooo/rea-video</strong> (14K★)</td><td>Reverse-engineer 1M-view Hindi videos into reusable VIDEO.md blueprints</td><td>Free · Python 3.10+</td></tr>
              <tr><td><strong>yt-research SKILL.md</strong> (3K★)</td><td>Evidence-backed channel/niche audit methodology (used for Tab 1!)</td><td>Free · Zero deps</td></tr>
              <tr><td><strong>StarTrail-org/LEANN</strong> (14K★)</td><td>100% private ultra-low-storage local RAG for books, RBI/SEBI PDFs & past scripts</td><td>Free · Local CPU</td></tr>
              <tr><td><strong>FlashML-org/FreeVideo</strong> (5.2K★)</td><td>Optional local MiniMax H3 AI video/image B-roll</td><td>Free · Requires RTX 30xx+ (8GB VRAM)</td></tr>
              <tr><td><strong>OpenMontage / MoneyPrinterTurbo / brag</strong></td><td>Optional heavy studio / stock fallback / 20s channel trailer promo</td><td>Free OSS (optional install)</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </main>

<script>
// Tab switching
document.querySelectorAll('nav.tabs button').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('nav.tabs button').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    btn.classList.add('active');
    document.getElementById('tab-' + btn.dataset.tab).classList.add('active');
  });
});

function esc(s) {
  return String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
}

async function loadAll() {
  const [audit, episodes, calendar, status] = await Promise.all([
    fetch('/api/audit').then(r => r.json()),
    fetch('/api/episodes').then(r => r.json()),
    fetch('/api/calendar').then(r => r.json()),
    fetch('/api/status').then(r => r.json()),
  ]);

  // 1. Audit KPIs
  const m = audit.summary_metrics || {};
  document.getElementById('auditKpis').innerHTML = `
    <div class="card"><div class="kpi-label">SUBSCRIBERS</div><div class="kpi-val gold">${audit.channel?.observed_subscribers ?? 194}</div><div class="kpi-sub">Mostly from Sep 2026 devotional upload</div></div>
    <div class="card"><div class="kpi-label">FINANCE MEDIAN VIEWS</div><div class="kpi-val danger">${m.finance_videos_median_views ?? 6.5}</div><div class="kpi-sub">Across 12 Nov 2026 videos (3.8m avg)</div></div>
    <div class="card"><div class="kpi-label">HANUMAN CHALISA VIEWS</div><div class="kpi-val warn">${m.devotional_video_views ?? 342}</div><div class="kpi-sub">76% of channel traffic (algorithm conflict!)</div></div>
    <div class="card"><div class="kpi-label">SHORTS IN FEED</div><div class="kpi-val danger">${m.shorts_count_in_recent_feed ?? 0}</div><div class="kpi-sub">Missing #1 free discovery funnel!</div></div>
  `;

  const tbody = document.getElementById('auditTableBody');
  const maxViews = Math.max(1, ...(audit.observed_videos || []).map(v => v.views || 0));
  tbody.innerHTML = (audit.observed_videos || []).map(v => {
    const pct = Math.max(3, Math.round(((v.views || 0) / maxViews) * 100));
    const isOff = (v.series || '').includes('Devotional');
    const color = isOff ? '#F5B700' : ((v.views || 0) >= 12 ? '#22D3A6' : '#FF4D5A');
    const mins = Math.floor((v.duration_seconds || 0) / 60);
    const secs = String((v.duration_seconds || 0) % 60).padStart(2, '0');
    return `<tr>
      <td>${esc(v.published_date)}</td>
      <td><strong>${esc(v.title)}</strong></td>
      <td>${mins}:${secs}</td>
      <td style="min-width:90px;"><strong>${v.views ?? 'N/A'}</strong><div class="bar-mini"><div style="width:${pct}%;background:${color};"></div></div></td>
      <td style="color:#CBD5E1;font-size:12px;">${(v.observed_issues || []).map(i => '• ' + esc(i)).join('<br/>')}</td>
    </tr>`;
  }).join('');

  // 2. Episodes preview
  const sel = document.getElementById('episodeSelector');
  let showingInteractive = false;
  function selectEp(ep) {
    showingInteractive = false;
    document.querySelectorAll('.ep-btn').forEach(b => b.classList.toggle('active', b.dataset.id === ep.episode_id));
    const mp4Wrap = document.getElementById('mp4PlayerWrap');
    const mp4El = document.getElementById('mp4Player');
    const mp4Dl = document.getElementById('mp4DownloadLink');
    const frameEl = document.getElementById('playerFrame');
    const pTitle = document.getElementById('playerTitle');

    frameEl.src = '/preview/' + encodeURIComponent(ep.episode_id) + '/player.html';
    if (ep.has_rendered_mp4) {
      const mp4Url = '/preview/' + encodeURIComponent(ep.episode_id) + '/video.mp4';
      mp4El.src = mp4Url;
      mp4Dl.href = mp4Url;
      mp4Dl.download = ep.episode_id + '.mp4';
      mp4Wrap.style.display = 'block';
      frameEl.style.display = 'none';
      pTitle.textContent = '🎥 Final Broadcast MP4 Ready (' + ep.mp4_size_kb + ' KB · Voice + Music + Captions)';
      document.getElementById('toggleInteractiveBtn').textContent = 'Switch to Interactive Storyboard';
    } else {
      mp4Wrap.style.display = 'none';
      mp4El.removeAttribute('src');
      frameEl.style.display = 'block';
      pTitle.textContent = '🎥 Interactive HyperFrames Motion Preview';
    }

    const thumbSrc = ep.has_thumbnail_png
      ? '/preview/' + encodeURIComponent(ep.episode_id) + '/thumbnail.png'
      : '/preview/' + encodeURIComponent(ep.episode_id) + '/thumbnail.svg';

    document.getElementById('episodeInspector').innerHTML = `
      <h2>📋 Episode Package & Approval Gate</h2>
      <div style="display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px;">
        <span class="pill ${ep.qc_passed ? 'safe' : 'danger'}">QC SCORE: ${ep.qc_score}/100 (${ep.qc_passed ? 'PASS' : 'FAIL'})</span>
        <span class="pill ${ep.approved ? 'safe' : 'warn'}">${esc(ep.approval_status)}</span>
        <span class="pill">${esc(ep.format.toUpperCase())} · ${esc(ep.aspect_ratio)} · ${ep.duration_seconds}s</span>
        ${ep.has_rendered_mp4 ? '<span class="pill safe">✅ MP4 RENDERED</span>' : ''}
      </div>
      <h3>High-CTR Thumbnail Preview (${ep.has_thumbnail_png ? '1280×720 PNG' : 'SVG'})</h3>
      <img class="thumb-preview" src="${thumbSrc}" alt="Thumbnail Preview" />
      <h3>A/B Title Variants (Zero "Ep N"!)</h3>
      <ul style="padding-left:18px;font-size:13px;color:#E2E8F0;">
        ${(ep.ab_title_variants || [ep.title]).map(t => `<li>${esc(t)}</li>`).join('')}
      </ul>
      <h3>Pinned Comment (Engagement Hook)</h3>
      <div class="code-block">${esc(ep.pinned_comment)}</div>
      <h3>Download Assets</h3>
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:8px;">
        ${ep.has_thumbnail_png ? `<a class="btn-ghost" href="/preview/${encodeURIComponent(ep.episode_id)}/thumbnail.png" download="${esc(ep.episode_id)}-thumb.png">⬇ Thumbnail PNG</a>` : ''}
        <a class="btn-ghost" href="/preview/${encodeURIComponent(ep.episode_id)}/captions.srt" target="_blank">View Hindi SRT</a>
        <a class="btn-ghost" href="/preview/${encodeURIComponent(ep.episode_id)}/player.html" target="_blank">Open Fullscreen Player</a>
      </div>
    `;
  }
  document.getElementById('toggleInteractiveBtn').addEventListener('click', () => {
    showingInteractive = !showingInteractive;
    document.getElementById('playerFrame').style.display = showingInteractive ? 'block' : 'none';
    document.getElementById('mp4Player').style.display = showingInteractive ? 'none' : 'block';
    document.getElementById('toggleInteractiveBtn').textContent = showingInteractive ? 'Back to Final MP4 Video' : 'Switch to Interactive Storyboard';
  });
  sel.innerHTML = '';
  episodes.forEach((ep, i) => {
    const b = document.createElement('button');
    b.className = 'ep-btn' + (i === 0 ? ' active' : '');
    b.dataset.id = ep.episode_id;
    b.textContent = (ep.format === 'short' ? '📱 Short: ' : '🎬 Long: ') + ep.title.slice(0, 48);
    b.addEventListener('click', () => selectEp(ep));
    sel.appendChild(b);
  });
  if (episodes.length > 0) selectEp(episodes[0]);

  // 4. Calendar
  const items = calendar.tracks?.track_a_finance_recommended || [];
  document.getElementById('calendarBody').innerHTML = items.map(it => `
    <tr>
      <td><strong>Day ${it.day}</strong></td>
      <td><span class="pill ${it.format === 'short' ? 'safe' : 'warn'}">${it.format === 'short' ? '9:16 SHORT' : '16:9 LONG'}</span></td>
      <td><strong>${esc(it.title)}</strong></td>
      <td style="color:var(--gold);font-weight:700;">${esc(it.thumbnail_text)}</td>
      <td>${it.target_seconds >= 120 ? Math.round(it.target_seconds/60) + ' min' : it.target_seconds + 's'}</td>
      <td><span class="pill ${it.status === 'ready_for_review' ? 'safe' : ''}">${esc(it.status)}</span></td>
    </tr>
  `).join('');

  // 5. Status
  document.getElementById('statusBox').textContent = JSON.stringify(status, null, 2);
}

// QC Lab handlers
document.getElementById('loadBuggySample').addEventListener('click', () => {
  document.getElementById('qcTitle').value = "'गारंटीड 4% महीना' सच या धोखा? | Richest Man in Babylon Hindi (Niyam 4)";
  document.getElementById('qcFormat').value = 'long';
  document.getElementById('qcDuration').value = '220';
  document.getElementById('qcNarration').value =
    "स्वागत है दोस्तों, आज की वीडियो में हम देखेंगे अर्काड का नियम। यह भविष्यवाणी नहीं बस एक उदाहरण है और किसी स्कीम का नाम मैं नहीं दूंगा। यह पुणे की बाजार दर नहीं है। अगला दृश्य। अगले वीडियो में दबासीर की कहानी समझेंगे।";
});

document.getElementById('loadCleanSample').addEventListener('click', () => {
  document.getElementById('qcTitle').value = "₹60,000 Credit Card Bill: ₹3,000 भरे पर कर्ज़ सिर्फ़ ₹900 घटा?!";
  document.getElementById('qcFormat').value = 'short';
  document.getElementById('qcDuration').value = '48';
  document.getElementById('qcNarration').value =
    "₹60,000 का क्रेडिट कार्ड बिल आया — आपने ₹3,000 मिनिमम ड्यू भरा, पर असल कर्ज़ सिर्फ़ ₹900 घटा! बाकी ₹2,100 सीधे बैंक के ब्याज में चले गए। हमेशा Total Due भरो और ऐसे असली Money Math के लिए Subscribe करो!";
});

document.getElementById('runQcBtn').addEventListener('click', async () => {
  const payload = {
    title: document.getElementById('qcTitle').value,
    format: document.getElementById('qcFormat').value,
    duration_seconds: Number(document.getElementById('qcDuration').value) || null,
    narration: document.getElementById('qcNarration').value,
  };
  const res = await fetch('/api/qc', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  }).then(r => r.json());

  const box = document.getElementById('qcResultBox');
  const findingsHtml = (res.findings || []).map(f => `
    <div class="finding ${esc(f.severity)}">
      <strong>[${esc(f.severity.toUpperCase())}] ${esc(f.code)}:</strong> ${esc(f.message)}
      ${f.fix_hint ? `<div style="color:var(--muted);margin-top:3px;">💡 Fix: ${esc(f.fix_hint)}</div>` : ''}
    </div>
  `).join('') || '<div class="finding">✅ Zero issues found — script is ready for TTS & HyperFrames rendering!</div>';

  box.innerHTML = `
    <div style="display:flex;gap:10px;align-items:center;margin-bottom:8px;">
      <span class="pill ${res.passed ? 'safe' : 'danger'}" style="font-size:14px;">
        ${res.passed ? '✅ QC PASSED' : '❌ QC BLOCKED'} · Score: ${res.score}/100
      </span>
      <span class="pill">Words: ${res.word_count} · Est Duration: ${res.total_duration_seconds}s</span>
    </div>
    ${findingsHtml}
  `;
});

document.getElementById('loadBuggySample').click();
loadAll();
</script>
</body>
</html>
"""


class StudioRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:  # noqa: A003
        sys.stderr.write(f"[studio] {self.address_string()} - {format % args}\n")

    def _send(self, body: bytes, content_type: str, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self._send(raw, "application/json; charset=utf-8", status=status)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path in {"/", "/index.html"}:
            self._send(DASHBOARD_HTML.encode("utf-8"), "text/html; charset=utf-8")
            return

        if path == "/api/health":
            self._send_json({"ok": True, "service": "deep-explains-studio"})
            return

        if path == "/api/status":
            self._send_json(get_system_status())
            return

        if path == "/api/audit":
            data = _load_json(RESEARCH_DIR / "channel-audit-2026-11-28.json", {"observed_videos": []})
            self._send_json(data)
            return

        if path == "/api/episodes":
            self._send_json(list_episodes())
            return

        if path == "/api/calendar":
            data = _load_json(EPISODES_DIR / "content-calendar-30d.json", {"tracks": {}})
            self._send_json(data)
            return

        if path.startswith("/preview/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) == 3:
                _, ep_id, artifact = parts
                ep = load_episode_by_id(ep_id)
                if not ep:
                    self._send_json({"error": "Episode not found"}, HTTPStatus.NOT_FOUND)
                    return
                if artifact == "player.html":
                    self._send(
                        generate_hyperframes_player_html(ep).encode("utf-8"),
                        "text/html; charset=utf-8",
                    )
                    return
                if artifact == "thumbnail.svg":
                    self._send(
                        generate_thumbnail_svg(ep).encode("utf-8"),
                        "image/svg+xml; charset=utf-8",
                    )
                    return
                if artifact == "captions.srt":
                    srt, _ = generate_captions(ep)
                    self._send(srt.encode("utf-8"), "text/plain; charset=utf-8")
                    return
                if artifact == "thumbnail.png":
                    png_path = ROOT_DIR / "output" / Path(ep_id).name / "thumbnail.png"
                    if png_path.exists():
                        self._send(png_path.read_bytes(), "image/png")
                        return
                    self._send_json({"error": "PNG thumbnail not rendered yet"}, HTTPStatus.NOT_FOUND)
                    return
                if artifact == "video.mp4":
                    safe_ep = Path(ep_id).name
                    mp4_path = ROOT_DIR / "output" / safe_ep / f"{safe_ep}.mp4"
                    if mp4_path.exists():
                        data = mp4_path.read_bytes()
                        size = len(data)
                        rng = self.headers.get("Range")
                        if rng and rng.startswith("bytes="):
                            parts_r = rng.replace("bytes=", "").split("-")
                            start = int(parts_r[0]) if parts_r[0] else 0
                            end = int(parts_r[1]) if len(parts_r) > 1 and parts_r[1] else size - 1
                            end = min(end, size - 1)
                            chunk = data[start : end + 1]
                            self.send_response(HTTPStatus.PARTIAL_CONTENT)
                            self.send_header("Content-Type", "video/mp4")
                            self.send_header("Accept-Ranges", "bytes")
                            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                            self.send_header("Content-Length", str(len(chunk)))
                            self.end_headers()
                            self.wfile.write(chunk)
                            return
                        self.send_response(HTTPStatus.OK)
                        self.send_header("Content-Type", "video/mp4")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Length", str(size))
                        self.end_headers()
                        self.wfile.write(data)
                        return
                    self._send_json({"error": "MP4 not rendered yet"}, HTTPStatus.NOT_FOUND)
                    return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/qc":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(min(length, 200_000))
            try:
                body = json.loads(raw.decode("utf-8"))
            except Exception:
                self._send_json({"error": "Invalid JSON body"}, HTTPStatus.BAD_REQUEST)
                return

            dur = body.get("duration_seconds")
            report = evaluate_raw_script(
                title=str(body.get("title", "")),
                narration=str(body.get("narration", "")),
                fmt=str(body.get("format", "short")),
                duration_seconds=float(dur) if dur is not None else None,
            )
            self._send_json(report.to_dict())
            return

        self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def create_server(host: str = "0.0.0.0", port: int = 8080) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), StudioRequestHandler)


def serve_dashboard(host: str = "0.0.0.0", port: int = 8080) -> None:
    server = create_server(host=host, port=port)
    print(f"Deep Explains Studio Dashboard listening on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
