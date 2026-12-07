"""Natural Human-First Hindi TTS Provider Adapter.

Supports (free-first auto chain):
  1. `omnivoice` (`k2-fsa/OmniVoice` Python API or local server) — Zero-shot voice
     cloning (clone your own 5s Hindi voice clip!) & Voice Design in 600+ languages.
  2. `voicestudio` (`debpalash/voicestudio` local server or CLI) — Local studio voices.
  3. `google-chirp3` (`OpenMontage` free-tier recommendation: 1M chars/mo FREE) —
     Google Cloud TTS `hi-IN-Chirp3-HD-Orus` ultra-natural male Hindi narrator.
  4. `edge-tts` (zero-key GitHub Actions default) — Per-scene expressive male Hindi
     narrator (`hi-IN-MadhurNeural`) with natural breath pauses & exact millisecond
     `scene_timing.json` alignment (`cinematic-skill` pattern), NEVER flat female AI!
  5. Paid APIs (`elevenlabs`, `openai`) — Strictly gated behind explicit user approval.
"""

from __future__ import annotations

import base64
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

# Warm natural human female Hindi narrator defaults (per user preference!)
DEFAULT_FEMALE_EDGE_VOICE = "hi-IN-SwaraNeural"
DEFAULT_EDGE_VOICE = DEFAULT_FEMALE_EDGE_VOICE
DEFAULT_GOOGLE_CHIRP3_VOICE = "hi-IN-Chirp3-HD-Aoede"
# The engine validates these tokens against its own taxonomy; a bad token aborts the render.
# Valid English items: female/male, child/young adult/elder, <pitch>, <accent>, whisper.
DEFAULT_OMNIVOICE_INSTRUCT = "female, young adult, moderate pitch"
DEFAULT_VOICE_REF_AUDIO = Path(__file__).resolve().parents[2] / "assets" / "voices" / "deep_explains_female_ref.mp3"
DEFAULT_VOICE_REF_TEXT_FILE = DEFAULT_VOICE_REF_AUDIO.with_suffix(".txt")
FALLBACK_VOICE_REF_TEXT = (
    "साठ हज़ार रुपये का क्रेडिट कार्ड बिल आया, आपने तीन हज़ार रुपये भर दिए, "
    "लेकिन आपका कर्ज़ सिर्फ नौ सौ रुपये कम हुआ! आइए समझते हैं बैंक का ये छुपा हुआ गणित।"
)


def voice_ref_text(path: Path | None = None) -> str:
    """The words spoken in the reference clip.

    Cloning conditions on the clip AND its transcript, so a transcript that does not match the audio
    teaches the model a wrong alignment. The sidecar file is the source of truth; the constant is only a
    fallback for a checkout that lost the sidecar.
    """
    sidecar = (path or DEFAULT_VOICE_REF_AUDIO).with_suffix(".txt")
    try:
        text = sidecar.read_text(encoding="utf-8").strip()
        if text:
            return text
    except OSError:
        pass
    return FALLBACK_VOICE_REF_TEXT


DEFAULT_VOICE_REF_TEXT = voice_ref_text()

# Per-scene expressive female conversational prosody (native neural speed — ZERO atempo artifacts!
# Keeps Shorts crisp & engaging ~55-62s for higher Shorts Shelf retention while staying natural & warm.)
SCENE_PROSODY: dict[str, tuple[str, str, float]] = {
    # layout -> (edge_rate, edge_pitch, pause_after_seconds)
    "shock_hero": ("+9%", "-1Hz", 0.24),
    "split_bars": ("+7%", "-2Hz", 0.22),
    "stamp_alert": ("+4%", "-3Hz", 0.30),
    "comparison_cards": ("+7%", "-1Hz", 0.22),
    "checklist_cta": ("+7%", "-1Hz", 0.28),
}


@dataclass
class TTSResult:
    provider: str
    voice: str
    status: str  # "synthesized" | "dry_run" | "unavailable"
    audio_path: str | None
    normalized_text_path: str
    pronunciation_fixes: list[dict[str, str]]
    note: str
    scene_timing_path: str | None = None


def _find_ffmpeg() -> str | None:
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        return sys_ff
    try:
        import imageio_ffmpeg  # type: ignore

        return str(imageio_ffmpeg.get_ffmpeg_exe())
    except Exception:
        return None


def _probe_duration_sec(media_path: Path, ffmpeg_bin: str | None = None) -> float:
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
            return max(0.2, float(out))
        except Exception:
            pass
    ff = ffmpeg_bin or _find_ffmpeg()
    if ff:
        proc = subprocess.run([ff, "-i", str(media_path)], capture_output=True, text=True)
        for line in proc.stderr.splitlines():
            if "Duration:" in line:
                part = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
                hms = part.split(":")
                if len(hms) == 3:
                    try:
                        return max(0.2, float(hms[0]) * 3600 + float(hms[1]) * 60 + float(hms[2]))
                    except ValueError:
                        pass
    return 4.0


def _stitch_scene_clips_with_pauses(
    clip_specs: list[tuple[dict[str, Any], Path, float]],
    output_audio: Path,
    timing_json_path: Path,
    ffmpeg_bin: str,
) -> tuple[Path, Path]:
    """Join per-scene narration clips with natural human breath pauses & write exact scene_timing.json."""
    filter_parts: list[str] = []
    inputs: list[str] = []
    concat_labels: list[str] = []

    cursor = 0.0
    timing_entries: list[dict[str, Any]] = []
    in_idx = 0

    for idx, (scene, clip_path, pause_after) in enumerate(clip_specs):
        dur = _probe_duration_sec(clip_path, ffmpeg_bin=ffmpeg_bin)
        inputs += ["-i", str(clip_path)]
        # Normalize each clip to 48kHz mono PCM stream and trim dead trailing silence gently
        lbl = f"s{idx}"
        filter_parts.append(
            f"[{in_idx}:a]aformat=sample_rates=48000:channel_layouts=mono[{lbl}]"
        )
        concat_labels.append(f"[{lbl}]")
        in_idx += 1

        start_t = round(cursor, 3)
        actual_pause = pause_after if idx < len(clip_specs) - 1 else 0.45
        end_t = round(cursor + dur + actual_pause, 3)
        timing_entries.append(
            {
                "id": str(scene.get("id", f"scene_{idx}")),
                "start": start_t,
                "end": end_t,
                "speech_duration": round(dur, 3),
                "pause_after": round(actual_pause, 3),
            }
        )
        cursor = end_t

        # Insert natural breath silence gap
        gap_lbl = f"g{idx}"
        filter_parts.append(
            f"aevalsrc=0:channel_layout=mono:sample_rate=48000:duration={actual_pause:.3f}[{gap_lbl}]"
        )
        concat_labels.append(f"[{gap_lbl}]")

    n_segs = len(concat_labels)
    filter_complex = ";".join(filter_parts) + f";{''.join(concat_labels)}concat=n={n_segs}:v=0:a=1[out]"
    cmd = [
        ffmpeg_bin,
        "-y",
        *inputs,
        "-filter_complex",
        filter_complex,
        "-map",
        "[out]",
        "-c:a",
        "pcm_s16le",
        str(output_audio),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not output_audio.exists():
        raise RuntimeError(f"FFmpeg scene narration stitch failed: {proc.stderr[-1000:]}")

    timing_payload = {
        "total_duration": round(cursor, 3),
        "scenes": timing_entries,
    }
    timing_json_path.write_text(json.dumps(timing_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return output_audio, timing_json_path


def _join_sentence_clips(
    clips: list[Path],
    pauses: list[float],
    out_mp3: Path,
    gap_dir: Path,
    ffmpeg_bin: str,
) -> float:
    """Join one scene's sentence clips, inserting the prosody pauses between them.

    Returns the pause that should follow the whole scene. Keeping the gaps as real silence (rather
    than asking the engine for a longer rate) is what makes a question feel answered.
    """
    gap_dir.mkdir(parents=True, exist_ok=True)
    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    idx = 0
    for i, clip in enumerate(clips):
        inputs += ["-i", str(clip)]
        lbl = f"c{i}"
        filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=mono[{lbl}]")
        labels.append(f"[{lbl}]")
        idx += 1
        pause = pauses[i] if i < len(pauses) else 0.0
        # Only the gaps BETWEEN sentences matter here; the scene-level pause is applied later.
        if i < len(clips) - 1 and pause > 0.01:
            gap = gap_dir / f"g{i}.wav"
            subprocess.run(
                [ffmpeg_bin, "-y", "-f", "lavfi", "-i",
                 f"anullsrc=r=48000:cl=mono", "-t", f"{pause:.3f}", "-c:a", "pcm_s16le", str(gap)],
                capture_output=True, text=True,
            )
            inputs += ["-i", str(gap)]
            gl = f"g{i}"
            filters.append(f"[{idx}:a]aformat=sample_rates=48000:channel_layouts=mono[{gl}]")
            labels.append(f"[{gl}]")
            idx += 1

    n = len(labels)
    filter_complex = ";".join(filters) + f";{''.join(labels)}concat=n={n}:v=0:a=1[out]"
    cmd = [ffmpeg_bin, "-y", *inputs, "-filter_complex", filter_complex, "-map", "[out]",
           "-c:a", "libmp3lame", "-q:a", "3", str(out_mp3)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out_mp3.exists():
        raise RuntimeError(f"ffmpeg sentence join failed: {proc.stderr[-600:]}")
    return pauses[-1] if pauses else 0.0

def _synthesize_scene_edge_tts(
    edge_bin: str,
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    out_mp3: Path,
) -> bool:
    cmd = [
        edge_bin,
        "--voice",
        voice,
        f"--rate={rate}",
        f"--pitch={pitch}",
        "--text",
        text,
        "--write-media",
        str(out_mp3),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 100:
        return True
    # Fallback without pitch flag if a multilingual voice rejects pitch overrides
    cmd_fallback = [
        edge_bin,
        "--voice",
        voice,
        f"--rate={rate}",
        "--text",
        text,
        "--write-media",
        str(out_mp3),
    ]
    proc2 = subprocess.run(cmd_fallback, capture_output=True, text=True)
    return proc2.returncode == 0 and out_mp3.exists() and out_mp3.stat().st_size > 100


def _synthesize_scene_google_chirp3(
    api_key: str,
    text: str,
    voice_name: str,
    out_mp3: Path,
    speaking_rate: float = 1.03,
) -> bool:
    """Call Google Cloud Text-to-Speech v1beta1 Chirp3-HD (1M chars/month FREE tier)."""
    url = f"https://texttospeech.googleapis.com/v1beta1/text:synthesize?key={api_key}"
    lang_code = "-".join(voice_name.split("-")[:2]) if "-" in voice_name else "hi-IN"
    body = {
        "input": {"text": text},
        "voice": {"languageCode": lang_code, "name": voice_name},
        "audioConfig": {
            "audioEncoding": "MP3",
            "speakingRate": speaking_rate,
            "effectsProfileId": ["headphone-class-device"],
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        b64 = data.get("audioContent")
        if not b64:
            return False
        out_mp3.write_bytes(base64.b64decode(b64))
        return out_mp3.exists() and out_mp3.stat().st_size > 100
    except Exception:
        return False


def _try_omnivoice_python(
    scenes: list[dict[str, Any]],
    output_dir: Path,
    ffmpeg_bin: str | None,
) -> tuple[Path, Path | None, str] | None:
    """Run local k2-fsa/OmniVoice Python API (Zero-Shot Voice Cloning or Male Voice Design)."""
    try:
        import soundfile as sf  # type: ignore
        import torch  # type: ignore
        from omnivoice import OmniVoice, VoiceClonePrompt  # type: ignore
    except ImportError:
        return None

    device = "cuda:0" if torch.cuda.is_available() else ("mps" if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available() else "cpu")
    dtype = torch.float16 if device != "cpu" else torch.float32
    model_id = os.environ.get("OMNIVOICE_MODEL", "k2-fsa/OmniVoice")
    model = OmniVoice.from_pretrained(model_id, device_map=device, dtype=dtype)

    prompt_pt = os.environ.get("OMNIVOICE_PROMPT_PT", "").strip()
    ref_audio = os.environ.get("OMNIVOICE_REF_AUDIO", "").strip()
    ref_text = os.environ.get("OMNIVOICE_REF_TEXT", "").strip()
    if not ref_audio and DEFAULT_VOICE_REF_AUDIO.exists():
        ref_audio = str(DEFAULT_VOICE_REF_AUDIO)
        ref_text = ref_text or DEFAULT_VOICE_REF_TEXT
    instruct = os.environ.get("OMNIVOICE_INSTRUCT", DEFAULT_OMNIVOICE_INSTRUCT).strip()
    num_step = int(os.environ.get("OMNIVOICE_STEPS", "24"))

    clone_prompt = None
    if prompt_pt and Path(prompt_pt).exists():
        clone_prompt = VoiceClonePrompt.load(prompt_pt)
    elif ref_audio and Path(ref_audio).exists():
        # Passing a transcript that does not match the clip is worse than passing none, so only send it
        # when the sidecar actually describes this file.
        sidecar = Path(ref_audio).with_suffix(".txt")
        verified = sidecar.exists() and ref_text.strip() == sidecar.read_text(encoding="utf-8").strip()
        if ref_text and not verified:
            print(f"[omnivoice] no matching transcript for {Path(ref_audio).name}; "
                  f"cloning on the audio alone")
            ref_text = ""
        clone_prompt = model.create_voice_clone_prompt(
            ref_audio=ref_audio,
            ref_text=ref_text or None,
        )

    clips_dir = output_dir / "_tts_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    clip_specs: list[tuple[dict[str, Any], Path, float]] = []

    for idx, scene in enumerate(scenes):
        raw = str(scene.get("narration", "")).strip()
        if not raw:
            continue
        norm, _ = normalize_text_for_tts(raw)
        layout = str(scene.get("layout", "shock_hero"))
        _, _, pause_after = SCENE_PROSODY.get(layout, ("+3%", "-2Hz", 0.30))
        # Same prosody source as edge-tts, expressed in OmniVoice's own controls: `speed` is a real
        # multiplier here, so a question can slow down and a warning can tighten.
        from deep_explains.tts_prosody import scene_delivery

        deliveries = scene_delivery(norm, layout)
        base_speed = float(os.environ.get("OMNIVOICE_SPEED", "1.0"))
        if len(deliveries) <= 1:
            speed = base_speed
        else:
            # The scene's overall cue is the average of its sentences; per-sentence variation is applied
            # by synthesizing each sentence and joining them below.
            speed = base_speed

        seg_paths: list[Path] = []
        seg_pauses: list[float] = []
        base_speed_env = base_speed
        for d_i, d in enumerate(deliveries or [type("D", (), {"text": norm, "rate_pct": 0, "pause_after": pause_after})()]):
            kwargs: dict[str, Any] = {"text": d.text, "num_step": num_step}
            spd = round(base_speed_env * (1.0 + d.rate_pct / 100.0), 3)
            if abs(spd - 1.0) > 0.001:
                kwargs["speed"] = spd
            if clone_prompt is not None:
                kwargs["voice_clone_prompt"] = clone_prompt
            else:
                kwargs["instruct"] = instruct
            audio = model.generate(**kwargs)
            seg = clips_dir / f"scene_{idx:02d}_s{d_i:02d}.wav"
            sf.write(str(seg), audio[0], 24000)
            seg_paths.append(seg)
            seg_pauses.append(getattr(d, "pause_after", pause_after))
        wav_path = clips_dir / f"scene_{idx:02d}.wav"
        if len(seg_paths) == 1:
            shutil.copy2(seg_paths[0], wav_path)
        else:
            # Insert the prosody pauses between sentences, exactly as the edge-tts path does.
            pieces = []
            for k, seg in enumerate(seg_paths):
                pieces.append(seg)
                gap = seg_pauses[k] if k < len(seg_pauses) else 0.0
                if k < len(seg_paths) - 1 and gap > 0.01 and ffmpeg_bin:
                    gap_wav = clips_dir / f"scene_{idx:02d}_g{k}.wav"
                    subprocess.run(
                        [ffmpeg_bin, "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                         "-t", f"{gap:.3f}", "-c:a", "pcm_s16le", str(gap_wav)],
                        capture_output=True, text=True,
                    )
                    pieces.append(gap_wav)
            concat_list = clips_dir / f"scene_{idx:02d}_list.txt"
            concat_list.write_text("".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
            subprocess.run(
                [ffmpeg_bin, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                 "-c:a", "pcm_s16le", str(wav_path)],
                capture_output=True, text=True, cwd=str(clips_dir),
            )
        if not wav_path.exists():
            wav_path = seg_paths[0]
        clip_specs.append((scene, wav_path, seg_pauses[-1] if seg_pauses else pause_after))

    if not clip_specs:
        return None

    out_wav = output_dir / "voiceover.wav"
    timing_json = output_dir / "scene_timing.json"
    if ffmpeg_bin and len(clip_specs) > 1:
        _stitch_scene_clips_with_pauses(clip_specs, out_wav, timing_json, ffmpeg_bin)
        return out_wav, timing_json, f"omnivoice ({'cloned' if clone_prompt else instruct})"

    shutil.copy2(clip_specs[0][1], out_wav)
    return out_wav, None, f"omnivoice ({'cloned' if clone_prompt else instruct})"


def synthesize_narration(
    episode: dict[str, Any],
    output_dir: Path,
    provider: str | None = None,
    voice: str | None = None,
    allow_paid: bool = False,
) -> TTSResult:
    """Normalize Hindi narration and synthesize via natural human-first free/OSS TTS."""
    output_dir.mkdir(parents=True, exist_ok=True)
    chosen_provider = (provider or os.environ.get("TTS_PROVIDER", "dry-run")).strip().lower()
    chosen_voice = voice or os.environ.get("EDGE_TTS_VOICE", DEFAULT_FEMALE_EDGE_VOICE)

    scenes = [s for s in episode.get("scenes", []) if str(s.get("narration", "")).strip()]
    raw_lines = [str(s.get("narration", "")).strip() for s in scenes]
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

    if chosen_provider == "dry-run":
        return TTSResult(
            provider="dry-run",
            voice=chosen_voice,
            status="dry_run",
            audio_path=None,
            normalized_text_path=str(text_path),
            pronunciation_fixes=fixes,
            note="Dry-run TTS complete — pronunciation-normalized Hindi narration saved to narration_tts.txt.",
        )

    ffmpeg_bin = _find_ffmpeg()
    audio_wav = output_dir / "voiceover.wav"
    audio_mp3 = output_dir / "voiceover.mp3"
    timing_json = output_dir / "scene_timing.json"

    # Build provider fallback chain when provider == "auto"
    chain = (
        ["omnivoice", "voicestudio", "google-chirp3", "edge-tts"]
        if chosen_provider == "auto"
        else [chosen_provider]
    )

    for backend in chain:
        # 1. k2-fsa/OmniVoice (Python API voice cloning / voice design OR local server)
        if backend == "omnivoice":
            py_res = _try_omnivoice_python(scenes, output_dir, ffmpeg_bin)
            if py_res is not None:
                wav_p, t_p, v_desc = py_res
                return TTSResult(
                    provider="omnivoice",
                    voice=v_desc,
                    status="synthesized",
                    audio_path=str(wav_p),
                    normalized_text_path=str(text_path),
                    pronunciation_fixes=fixes,
                    note="Synthesized natural human voice via local k2-fsa/OmniVoice Python engine.",
                    scene_timing_path=str(t_p) if t_p else None,
                )
            base_url = os.environ.get("OMNIVOICE_URL", "").strip()
            if base_url or chosen_provider == "omnivoice":
                endpoint = f"{(base_url or 'http://127.0.0.1:7860').rstrip('/')}/api/tts"
                payload = json.dumps(
                    {
                        "text": normalized_script,
                        "language": "hi",
                        "instruct": os.environ.get("OMNIVOICE_INSTRUCT", DEFAULT_OMNIVOICE_INSTRUCT),
                        "voice": chosen_voice,
                    }
                ).encode("utf-8")
                try:
                    req = urllib.request.Request(
                        endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST"
                    )
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        audio_wav.write_bytes(resp.read())
                    return TTSResult(
                        provider="omnivoice",
                        voice=chosen_voice,
                        status="synthesized",
                        audio_path=str(audio_wav),
                        normalized_text_path=str(text_path),
                        pronunciation_fixes=fixes,
                        note=f"Synthesized natural Hindi voice via OmniVoice server ({endpoint}).",
                    )
                except Exception:
                    pass

        # 2. debpalash/voicestudio (local REST server or CLI)
        elif backend == "voicestudio":
            base_url = os.environ.get("VOICESTUDIO_URL", "").strip()
            if base_url or chosen_provider == "voicestudio":
                endpoint = f"{(base_url or 'http://127.0.0.1:8188').rstrip('/')}/api/tts"
                payload = json.dumps(
                    {"text": normalized_script, "language": "hi", "voice": chosen_voice}
                ).encode("utf-8")
                try:
                    req = urllib.request.Request(
                        endpoint, data=payload, headers={"Content-Type": "application/json"}, method="POST"
                    )
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        audio_wav.write_bytes(resp.read())
                    return TTSResult(
                        provider="voicestudio",
                        voice=chosen_voice,
                        status="synthesized",
                        audio_path=str(audio_wav),
                        normalized_text_path=str(text_path),
                        pronunciation_fixes=fixes,
                        note=f"Synthesized natural Hindi voice via VoiceStudio ({endpoint}).",
                    )
                except Exception:
                    pass

        # 3. Google Cloud Chirp3-HD (OpenMontage free-tier pick: 1M chars/month FREE!)
        elif backend == "google-chirp3":
            api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
            if api_key:
                chirp_voice = os.environ.get("GOOGLE_TTS_VOICE", DEFAULT_GOOGLE_CHIRP3_VOICE)
                clips_dir = output_dir / "_tts_clips"
                clips_dir.mkdir(parents=True, exist_ok=True)
                clip_specs: list[tuple[dict[str, Any], Path, float]] = []
                all_ok = True
                for idx, scene in enumerate(scenes):
                    norm, _ = normalize_text_for_tts(str(scene.get("narration", "")).strip())
                    layout = str(scene.get("layout", "shock_hero"))
                    _, _, pause_after = SCENE_PROSODY.get(layout, ("+3%", "-2Hz", 0.30))
                    rate_val = 1.06 if layout == "shock_hero" else (0.98 if layout == "stamp_alert" else 1.02)
                    c_mp3 = clips_dir / f"scene_{idx:02d}.mp3"
                    if not _synthesize_scene_google_chirp3(api_key, norm, chirp_voice, c_mp3, speaking_rate=rate_val):
                        all_ok = False
                        break
                    clip_specs.append((scene, c_mp3, pause_after))
                if all_ok and clip_specs and ffmpeg_bin:
                    _stitch_scene_clips_with_pauses(clip_specs, audio_wav, timing_json, ffmpeg_bin)
                    shutil.rmtree(clips_dir, ignore_errors=True)
                    return TTSResult(
                        provider="google-chirp3",
                        voice=chirp_voice,
                        status="synthesized",
                        audio_path=str(audio_wav),
                        normalized_text_path=str(text_path),
                        pronunciation_fixes=fixes,
                        note=f"Synthesized studio-grade human Hindi voice via Google Chirp3-HD ({chirp_voice}, 1M chars/mo free tier).",
                        scene_timing_path=str(timing_json),
                    )
                shutil.rmtree(clips_dir, ignore_errors=True)

        # 4. Expressive Per-Sentence Edge-TTS (zero-key GitHub Actions default)
        elif backend == "edge-tts":
            edge_bin = shutil.which("edge-tts")
            if edge_bin:
                # Per-SENTENCE synthesis: each sentence carries its own rate/pitch/pause from the
                # prosody engine, so a question lifts, a money figure slows, and a warning tightens.
                # One flat rate per scene is what made the old voice read as a machine.
                from deep_explains.tts_prosody import scene_delivery

                if ffmpeg_bin and len(scenes) >= 1:
                    clips_dir = output_dir / "_tts_clips"
                    clips_dir.mkdir(parents=True, exist_ok=True)
                    clip_specs_e: list[tuple[dict[str, Any], Path, float]] = []
                    all_ok = True
                    for idx, scene in enumerate(scenes):
                        norm, _ = normalize_text_for_tts(str(scene.get("narration", "")).strip())
                        layout = str(scene.get("layout", "shock_hero"))
                        deliveries = scene_delivery(norm, layout)
                        if not deliveries:
                            continue
                        seg_paths: list[Path] = []
                        seg_pauses: list[float] = []
                        for s_i, d in enumerate(deliveries):
                            seg_mp3 = clips_dir / f"scene_{idx:02d}_s{s_i:02d}.mp3"
                            if not _synthesize_scene_edge_tts(
                                edge_bin, d.text, chosen_voice, d.edge_rate(), d.edge_pitch(), seg_mp3
                            ):
                                all_ok = False
                                break
                            seg_paths.append(seg_mp3)
                            seg_pauses.append(d.pause_after)
                        if not all_ok:
                            break
                        # Join the sentence clips of this scene into one scene clip, keeping the
                        # micro-pauses the cues asked for.
                        scene_mp3 = clips_dir / f"scene_{idx:02d}.mp3"
                        if len(seg_paths) == 1:
                            shutil.copy2(seg_paths[0], scene_mp3)
                            scene_pause = seg_pauses[0]
                        else:
                            scene_pause = _join_sentence_clips(
                                seg_paths, seg_pauses, scene_mp3, clips_dir / f"scene_{idx:02d}_gaps", ffmpeg_bin
                            )
                        clip_specs_e.append((scene, scene_mp3, scene_pause))
                    if all_ok and clip_specs_e:
                        _stitch_scene_clips_with_pauses(clip_specs_e, audio_wav, timing_json, ffmpeg_bin)
                        shutil.rmtree(clips_dir, ignore_errors=True)
                        return TTSResult(
                            provider="edge-tts",
                            voice=chosen_voice,
                            status="synthesized",
                            audio_path=str(audio_wav),
                            normalized_text_path=str(text_path),
                            pronunciation_fixes=fixes,
                            note=(
                                f"Synthesized per-scene expressive male Hindi narration ({chosen_voice}) "
                                "with natural breath pauses & exact scene_timing.json sync."
                            ),
                            scene_timing_path=str(timing_json),
                        )
                    shutil.rmtree(clips_dir, ignore_errors=True)

                # Single-pass fallback if FFmpeg isn't available yet
                if _synthesize_scene_edge_tts(edge_bin, normalized_script, chosen_voice, "+3%", "-2Hz", audio_mp3):
                    return TTSResult(
                        provider="edge-tts",
                        voice=chosen_voice,
                        status="synthesized",
                        audio_path=str(audio_mp3),
                        normalized_text_path=str(text_path),
                        pronunciation_fixes=fixes,
                        note=f"Synthesized expressive male Hindi narration ({chosen_voice}).",
                    )

    return TTSResult(
        provider=chosen_provider,
        voice=chosen_voice,
        status="unavailable",
        audio_path=None,
        normalized_text_path=str(text_path),
        pronunciation_fixes=fixes,
        note=(
            f"No TTS backend available for provider='{chosen_provider}'. "
            "Install `pip install edge-tts` (free) or `pip install omnivoice` / configure GOOGLE_API_KEY."
        ),
    )
