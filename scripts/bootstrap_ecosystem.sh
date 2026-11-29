#!/usr/bin/env bash
# Opt-in installer for the complementary open-source repositories integrated into
# Deep Explains Studio (all installed cleanly into gitignored `external/`).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
EXT_DIR="$ROOT_DIR/external"
mkdir -p "$EXT_DIR"

usage() {
  cat <<'EOF'
Deep Explains — Open-Source Ecosystem Bootstrapper (100% Free OSS)
Installs optional external engines into gitignored `external/` directory.

Usage:
  bash scripts/bootstrap_ecosystem.sh <component>

Featured Natural-Human Voice & Cinema Stack (5 Core Repos):
  openmontage       Clone OpenMontageInc/OpenMontage (Agentic Video Studio & Audio Mixing)
  omnivoice         Clone k2-fsa/OmniVoice (Zero-Shot 600+ Language Hindi Voice Cloning)
  voicestudio       Clone debpalash/voicestudio (Local Open-Source ElevenLabs Alternative)
  cinematic-skill   Clone Moh4696/cinematic-skill (Documentary SFX, Sidechain Ducking & Motion)
  brag              Clone latent-spaces/brag (High-Impact Spring Motion & Kinetic Launch Video)
  human-studio      Install ALL 5 core natural-voice + cinematic video repos at once!

Additional Optional Repos:
  hyperframes       Install HeyGen HyperFrames CLI (HTML/CSS/GSAP -> MP4 renderer)
  herk-edit-kit     Clone nateherkai/herk-edit-kit (Shorts pacing & 406 motion cards)
  yt-agent          Clone darkzOGx/youtube-automation-agent (Node.js operator console)
  rea-video         Clone JuneYaooo/rea-video (Viral video -> VIDEO.md reverse engineer)
  leann             Clone StarTrail-org/LEANN (Private 97%-smaller local RAG)
EOF
}

clone_if_missing() {
  local name="$1"
  local url="$2"
  if [[ -d "$EXT_DIR/$name" ]]; then
    echo "[skip] external/$name already exists."
  else
    echo "[clone] $url -> external/$name"
    git clone --depth 1 "$url" "$EXT_DIR/$name"
  fi
}

if [[ $# -lt 1 ]]; then
  usage
  exit 0
fi

case "$1" in
  -h|--help)
    usage
    ;;
  openmontage)
    clone_if_missing "OpenMontage" "https://github.com/OpenMontageInc/OpenMontage.git"
    ;;
  omnivoice)
    clone_if_missing "OmniVoice" "https://github.com/k2-fsa/OmniVoice.git"
    echo "Tip: pip install omnivoice soundfile — then set OMNIVOICE_REF_AUDIO=my_voice_5s.wav to clone your real Hindi voice!"
    ;;
  voicestudio)
    clone_if_missing "voicestudio" "https://github.com/debpalash/voicestudio.git"
    echo "Tip: Start VoiceStudio locally and set VOICESTUDIO_URL=http://127.0.0.1:8188"
    ;;
  cinematic-skill)
    clone_if_missing "cinematic-skill" "https://github.com/Moh4696/cinematic-skill.git"
    ;;
  brag)
    clone_if_missing "brag" "https://github.com/latent-spaces/brag.git"
    ;;
  human-studio)
    clone_if_missing "OpenMontage" "https://github.com/OpenMontageInc/OpenMontage.git"
    clone_if_missing "OmniVoice" "https://github.com/k2-fsa/OmniVoice.git"
    clone_if_missing "voicestudio" "https://github.com/debpalash/voicestudio.git"
    clone_if_missing "cinematic-skill" "https://github.com/Moh4696/cinematic-skill.git"
    clone_if_missing "brag" "https://github.com/latent-spaces/brag.git"
    echo "All 5 natural-voice + cinematic repos installed in external/!"
    ;;
  hyperframes)
    echo "Installing HyperFrames globally via npm..."
    npm install -g hyperframes
    ;;
  herk-edit-kit)
    clone_if_missing "herk-edit-kit" "https://github.com/nateherkai/herk-edit-kit.git"
    ;;
  yt-agent)
    clone_if_missing "youtube-automation-agent" "https://github.com/darkzOGx/youtube-automation-agent.git"
    ;;
  rea-video)
    clone_if_missing "rea-video" "https://github.com/JuneYaooo/rea-video.git"
    ;;
  leann)
    clone_if_missing "LEANN" "https://github.com/StarTrail-org/LEANN.git"
    ;;
  *)
    echo "Unknown component: $1" >&2
    usage
    exit 1
    ;;
esac
