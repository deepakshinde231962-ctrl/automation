# Evaluation of All 13 GitHub Repositories & Unified Architecture Map

We audited all **13 GitHub repositories** you shared (live GitHub API inspection on **2026-11-28**) to separate genuine production powerhouses from overlapping/hardware-heavy tools.

## Complete 13-Repo Breakdown

| # | Repository | Stars | License | Core Strength | Role in Deep Explains Stack | Hardware / Cost |
|---|---|---:|---|---|---|---|
| 1 | `darkzOGx/youtube-automation-agent` | 5.4K | MIT | End-to-end Node.js YouTube operator console with **human approval queue**, OAuth Desktop upload, analytics learning, free Gemini tier | **Core Channel Orchestrator Reference** (our repo implements the same approval-first safety model + lets you run it side-by-side) | Any PC (Node 18+), **Free** (Gemini free tier) |
| 2 | `heygen-com/hyperframes` | 92K | Apache-2.0 | Write HTML/CSS/GSAP → render deterministic 60fps MP4 via Chromium + FFmpeg | **#1 Visual Engine for Shorts & Explainers** — crisp Devanagari typography, animated ₹ counters, charts, zero garbled AI Hindi text! | Any CPU (Node 22+), **100% Free** |
| 3 | `Moh4696/cinematic-skill` | 1.1K | MIT | Python + Skia code-drawn documentaries (corkboard/studio/night camera pan, stamps, maps, word-timed counters, synthesized SFX) | **#1 Visual Engine for Flagship 10–14m Case Studies & Mysteries** | Any CPU (Python + Skia + FFmpeg), **100% Free** |
| 4 | `k2-fsa/OmniVoice` | 17.4K | Apache-2.0 | Zero-shot multilingual TTS for 600+ languages (Hindi supported!) with voice cloning & design | **#1 Local/Colab Natural Hindi Voice Engine** (replaces robotic TTS) | GPU / Google Colab free tier, **100% Free** |
| 5 | `debpalash/voicestudio` | 120K | AGPL-3.0 | Full local ElevenLabs alternative (GUI/API over OmniVoice/TTS, cloning, dubbing, transcription in 646 languages incl. Hindi) | **Desktop Voice & Caption Studio** for natural Hindi narration at ₹0 | Local PC/Mac (CUDA or Apple Silicon), **Free OSS** |
| 6 | `nateherkai/herk-edit-kit` | 3.2K | Custom | 15 HyperFrames editing skills + 406 motion-graphics cards, silence cutting, beat-sync, Shorts hook/payoff playbook | **Shorts Pacing & Motion-Card Playbook** (pattern interrupts every 2–3s) | CPU + HyperFrames, **Free** (optional paid Scribe/Kie skipped) |
| 7 | `JuneYaooo/rea-video` | 14.2K | Apache-2.0 | Reverse-engineers any viral video shot-by-shot into open `VIDEO.md` blueprints | **Competitor Viral Blueprint Extractor** (study 1M-view Hindi Shorts → clone structure, not content!) | Python 3.10+, **Free** (uses free/local VLM or API) |
| 8 | `jeremylongshore/.../yt-research/SKILL.md` | 3K | MIT | Evidence-based YouTube competitor research skill (`niche-analysis.json` + `niche-report.md`) | **Research & Audit Standard** — directly used to produce `research/channel-audit-2026-11-28.json` | Zero deps, **100% Free** |
| 9 | `StarTrail-org/LEANN` | 13.8K | MIT | Ultra-lightweight 100% private local RAG (97% storage savings, MCP-native) | **Private Research Memory** — index Indian RBI/SEBI PDFs, book notes, and past scripts so facts stay accurate & non-repetitive | Local CPU, **100% Free** |
| 10 | `OpenMontageInc/OpenMontage` | 84K | AGPL-3.0 | Massive 12-pipeline, 700+ skill agentic video studio (Remotion/FFmpeg/Flux/TTS) | **Optional Heavy Studio Suite** — overlaps with HyperFrames + Cinematic Skill; install selectively via `bootstrap_ecosystem.sh`, don't dump 700 files into repo | Python + Node, **Free OSS** (paid APIs optional) |
| 11 | `harry0703/MoneyPrinterTurbo` | 146K | MIT | Fast topic → stock footage + TTS + subtitles short video generator | **Avoid as Primary Engine** — generic Pexels stock-footage Shorts look "AI-slop" and suffer low retention in 2026; keep only as optional B-roll fallback | CPU, **Free** |
| 12 | `FlashML-org/FreeVideo` | 5.2K | Apache-2.0 | Local MiniMax H3 AI video/image generation on consumer GPU | **Optional Local AI B-Roll** — ONLY if your machine has **NVIDIA RTX 30xx+ (≥8GB VRAM) or Apple Silicon** | Requires RTX 30xx+ / Apple Silicon, **Free** |
| 13 | `latent-spaces/brag` | 22.8K | MIT | HyperFrames-powered 20-second launch video skill | **Channel Trailer / Series Teaser** utility (not for main episodes) | Node + HyperFrames, **Free** |

---

## Why We Combined the *Best 6* Instead of Dumping All 13 Blindly

Dumping 13 overlapping repositories (multiple AGPLv3 monorepos, 3 different renderers, 4 different TTS systems) creates dependency hell and license conflicts. Instead, this repository uses a **Clean 5-Layer Architecture**:

1. **Research & Reverse-Engineering Layer:** `yt-research` + `rea-video` (`VIDEO.md`) + `LEANN` (private book/RBI/SEBI RAG).
2. **Script & Hindi QC Layer (Built-in Python):** Retention-first Hindi scripts + automated `qc_script.py` catching mispronunciations (`दबासीर`→`द-बा-सीर`), leaked stage directions (`अगला दृश्य`), `Ep N` title traps, and disclaimer bloat.
3. **Voice Layer (Free-First):** `OmniVoice` / `VoiceStudio` (local) or `edge-tts` (`hi-IN-MadhurNeural` free cloud) — paid ElevenLabs strictly gated behind `--allow-paid`.
4. **Deterministic Visual Layer:** `HyperFrames` (HTML/CSS/GSAP → 60fps MP4 with crisp Hindi fonts & animated ₹ math) + `Cinematic Skill` (Skia documentary camera pans for 10–14m flagship videos) + `Herk Edit Kit` pacing rules.
5. **Approval-Gated Publishing & Learning Layer:** Built-in `youtube_publisher.py` + `dashboard.py` (inspired by `darkzOGx/youtube-automation-agent`) using your local untracked Desktop OAuth `config/credentials.json` — **NEVER uploads without explicit per-video human approval**.

Run `bash scripts/bootstrap_ecosystem.sh --help` anytime on your own PC to install the external OSS toolkits cleanly into the gitignored `external/` folder.
