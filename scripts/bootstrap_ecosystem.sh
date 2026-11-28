#!/usr/bin/env bash
# Opt-in installer for the complementary open-source repositories evaluated in
# research/github-ecosystem-review.md. Installs everything cleanly into gitignored `external/`.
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

Components:
  hyperframes       Install HeyGen HyperFrames CLI (HTML/CSS/GSAP -> MP4 renderer)
  cinematic-skill   Clone Moh4696/cinematic-skill (Skia documentary engine)
  herk-edit-kit     Clone nateherkai/herk-edit-kit (Shorts pacing & 406 motion cards)
  omnivoice         Clone k2-fsa/OmniVoice (Zero-shot 600-language Hindi TTS)
  voicestudio       Clone debpalash/voicestudio (Local ElevenLabs alternative)
  yt-agent          Clone darkzOGx/youtube-automation-agent (Node.js operator console)
  rea-video         Clone JuneYaooo/rea-video (Viral video -> VIDEO.md reverse engineer)
  leann             Clone StarTrail-org/LEANN (Private 97%-smaller local RAG)
  core              Install core free CPU stack (hyperframes + cinematic-skill + herk-edit-kit + rea-video)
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
  hyperframes)
    echo "Installing HyperFrames globally via npm..."
    npm install -g hyperframes
    ;;
  cinematic-skill)
    clone_if_missing "cinematic-skill" "https://github.com/Moh4696/cinematic-skill.git"
    ;;
  herk-edit-kit)
    clone_if_missing "herk-edit-kit" "https://github.com/nateherkai/herk-edit-kit.git"
    ;;
  omnivoice)
    clone_if_missing "OmniVoice" "https://github.com/k2-fsa/OmniVoice.git"
    ;;
  voicestudio)
    clone_if_missing "voicestudio" "https://github.com/debpalash/voicestudio.git"
    ;;
  yt-agent)
    clone_if_missing "youtube-automation-agent" "https://github.com/darkzOGx/youtube-automation-agent.git"
    echo "Next: cd external/youtube-automation-agent && npm install && npm run walkthrough"
    ;;
  rea-video)
    clone_if_missing "rea-video" "https://github.com/JuneYaooo/rea-video.git"
    ;;
  leann)
    clone_if_missing "LEANN" "https://github.com/StarTrail-org/LEANN.git"
    ;;
  core)
    clone_if_missing "cinematic-skill" "https://github.com/Moh4696/cinematic-skill.git"
    clone_if_missing "herk-edit-kit" "https://github.com/nateherkai/herk-edit-kit.git"
    clone_if_missing "rea-video" "https://github.com/JuneYaooo/rea-video.git"
    echo "Done! Next install HyperFrames CLI with: npm install -g hyperframes"
    ;;
  *)
    echo "Unknown component: $1" >&2
    usage
    exit 1
    ;;
esac
