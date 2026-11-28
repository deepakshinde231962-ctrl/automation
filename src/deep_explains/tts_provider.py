"""Free-first Hindi TTS provider adapter (OmniVoice, VoiceStudio, Edge-TTS, gated ElevenLabs)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from deep_explains.qc_script import normalize_text_for_tts
from deep_explains.security import require_paid_approval


@dataclass
class TTSResult:
    provider: str
    voice: str
    status: str  # "synthesized" | "dry_run" | "unavailable"
    audio_path: str | None
    normalized_text_path: str
    pronunciation_fixes: list[dict[str, str]]
    note: str


def synthesize_narration(
    episode: dict[str, Any],
    output_dir: Path,
    provider: str | None = None,
    voice: str | None = None,
    allow_paid: bool = False,
) -> TTSResult:
    """Normalize Hindi narration and synthesize via free-first local/OSS TTS."""
    output_dir.mkdir(parents=True, exist_ok=True)
    chosen_provider = (provider or os.environ.get("TTS_PROVIDER", "dry-run")).strip().lower()
    chosen_voice = voice or os.environ.get("EDGE_TTS_VOICE", "hi-IN-MadhurNeural")

    raw_lines = [str(s.get("narration", "")).strip() for s in episode.get("scenes", []) if s.get("narration")]
    raw_script = "\n\n".join(raw_lines)
    normalized_script, fixes = normalize_text_for_tts(raw_script)

    text_path = output_dir / "narration_tts.txt"
    text_path.write_text(normalized_script + "\n", encoding="utf-8")

    # Enforce paid provider approval gate
    if chosen_provider in {"elevenlabs", "openai", "openai-tts"}:
        require_paid_approval(chosen_provider, allow_paid=allow_paid)
        return TTSResult(
            provider=chosen_provider,
            voice=chosen_voice,
            status="dry_run",
            audio_path=None,
            normalized_text_path=str(text_path),
            pronunciation_fixes=fixes,
            note="Paid provider approved; configure API key in local .env to invoke live synthesis.",
        )

    audio_mp3 = output_dir / "voiceover.mp3"
    audio_wav = output_dir / "voiceover.wav"

    if chosen_provider == "edge-tts":
        edge_bin = shutil.which("edge-tts")
        if edge_bin:
            cmd = [
                edge_bin,
                "--voice",
                chosen_voice,
                "--text",
                normalized_script,
                "--write-media",
                str(audio_mp3),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and audio_mp3.exists():
                return TTSResult(
                    provider="edge-tts",
                    voice=chosen_voice,
                    status="synthesized",
                    audio_path=str(audio_mp3),
                    normalized_text_path=str(text_path),
                    pronunciation_fixes=fixes,
                    note="Synthesized free neural Hindi narration with edge-tts.",
                )
        return TTSResult(
            provider="edge-tts",
            voice=chosen_voice,
            status="unavailable",
            audio_path=None,
            normalized_text_path=str(text_path),
            pronunciation_fixes=fixes,
            note="edge-tts CLI not installed in this environment. Install locally with: pip install edge-tts",
        )

    if chosen_provider in {"omnivoice", "voicestudio"}:
        base_url = (
            os.environ.get("OMNIVOICE_URL", "http://127.0.0.1:7860")
            if chosen_provider == "omnivoice"
            else os.environ.get("VOICESTUDIO_URL", "http://127.0.0.1:8188")
        )
        endpoint = f"{base_url.rstrip('/')}/api/tts"
        payload = json.dumps(
            {"text": normalized_script, "language": "hi", "voice": chosen_voice}
        ).encode("utf-8")
        try:
            req = urllib.request.Request(
                endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST"
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                audio_wav.write_bytes(resp.read())
            return TTSResult(
                provider=chosen_provider,
                voice=chosen_voice,
                status="synthesized",
                audio_path=str(audio_wav),
                normalized_text_path=str(text_path),
                pronunciation_fixes=fixes,
                note=f"Synthesized free local Hindi voice via {chosen_provider} ({endpoint}).",
            )
        except Exception:
            return TTSResult(
                provider=chosen_provider,
                voice=chosen_voice,
                status="unavailable",
                audio_path=None,
                normalized_text_path=str(text_path),
                pronunciation_fixes=fixes,
                note=(
                    f"Local {chosen_provider} server not running at {base_url}. "
                    "Start OmniVoice / VoiceStudio locally (see scripts/bootstrap_ecosystem.sh) or use TTS_PROVIDER=edge-tts."
                ),
            )

    return TTSResult(
        provider="dry-run",
        voice=chosen_voice,
        status="dry_run",
        audio_path=None,
        normalized_text_path=str(text_path),
        pronunciation_fixes=fixes,
        note="Dry-run TTS complete — pronunciation-normalized Hindi narration saved to narration_tts.txt.",
    )
