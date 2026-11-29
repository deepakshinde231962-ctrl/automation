"""Procedural, 100% Royalty-Free / YPP-Safe Cinematic Score & Foley SFX Generator.

Inspired by `Moh4696/cinematic-skill` (`build_sfx.py` + `mix_soundtrack.py`):
- Generates SEPARATE `music_bed.wav` (warm 4-chord cinematic documentary progression
  with subtle bass pulse & room tone) and `sfx.wav` (rubber stamp slams, paper slides,
  highlighter swipes, rolling counter ticks, tension risers, and hook sub-drops).
- 100% synthesized in pure Python stdlib (`math`, `struct`, `wave`) at 48 kHz —
  ZERO copyrighted samples, ZERO Content ID risk for YouTube Partner Program (YPP).
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any

SAMPLE_RATE = 48000

# Cinematic D-minor documentary 4-chord progression (changes smoothly every 4 seconds):
# Bar 0: Dm (D2, A2, D3, F3)
# Bar 1: Bb (Bb1, F2, Bb2, D3)
# Bar 2: F  (F2, C3, F3, A3)
# Bar 3: A7 (A1, E2, A2, C#3)
CHORD_PROG: list[tuple[float, float, float, float]] = [
    (73.42, 110.00, 146.83, 174.61),
    (58.27, 87.31, 116.54, 146.83),
    (87.31, 130.81, 174.61, 220.00),
    (55.00, 82.41, 110.00, 138.59),
]


def _clamp16(val: float) -> int:
    return max(-32767, min(32767, int(val * 32767.0)))


def _write_mono_wav(output_wav: Path, samples_buf: bytearray, sample_rate: int = SAMPLE_RATE) -> Path:
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(samples_buf))
    return output_wav


def _build_sfx_cues(scenes: list[dict[str, Any]]) -> list[tuple[float, str, float]]:
    """Build scene-synced foley SFX cue list: (timestamp_sec, kind, duration_sec)."""
    cues: list[tuple[float, str, float]] = []
    for idx, scene in enumerate(scenes):
        t0 = float(scene.get("start", 0.0))
        layout = str(scene.get("layout", ""))
        if idx == 0:
            cues.append((0.04, "boom", 0.45))
            if layout == "shock_hero":
                # Subtle rolling counter ticks across the 0.35s..1.9s counter window
                for k in range(8):
                    cues.append((0.35 + k * 0.19, "tick", 0.06))
        elif layout == "stamp_alert":
            if t0 > 0.6:
                cues.append((max(0.0, t0 - 0.45), "riser", 0.45))
            cues.append((t0 + 0.10, "stamp", 0.38))
        elif layout == "comparison_cards":
            cues.append((t0, "slide", 0.30))
            cues.append((t0 + 0.28, "marker", 0.28))
        elif layout == "split_bars":
            cues.append((t0, "whoosh", 0.28))
            cues.append((t0 + 0.30, "marker", 0.25))
        elif layout == "checklist_cta":
            cues.append((t0, "whoosh", 0.28))
            for k in range(min(3, len(scene.get("items", [])))):
                cues.append((t0 + 0.15 + k * 0.55, "pop", 0.12))
        else:
            cues.append((t0, "whoosh", 0.28))
    return cues


def generate_music_and_sfx_stems(
    episode: dict[str, Any],
    music_wav: Path,
    sfx_wav: Path,
    total_duration: float | None = None,
    bed_volume: float = 0.14,
    sfx_volume: float = 0.30,
) -> tuple[Path, Path]:
    """Generate separate 48kHz music bed WAV and foley SFX WAV for sidechain ducking mix."""
    scenes = episode.get("scenes", [])
    dur = total_duration or max((float(s.get("end", 0.0)) for s in scenes), default=30.0)
    dur = max(2.0, float(dur))
    num_samples = int(dur * SAMPLE_RATE)

    cues = _build_sfx_cues(scenes)
    two_pi = 2.0 * math.pi
    music_buf = bytearray(num_samples * 2)
    sfx_buf = bytearray(num_samples * 2)

    seed = 133742
    bar_len = 4.0  # seconds per chord

    for i in range(num_samples):
        t = i / SAMPLE_RATE

        # Smooth fade-in (0.6s) and cinematic fade-out (1.2s)
        env = 1.0
        if t < 0.6:
            env = t / 0.6
        elif t > dur - 1.2:
            env = max(0.0, (dur - t) / 1.2)

        # Crossfade smoothly between chords in the 4-chord documentary progression
        bar_pos = t / bar_len
        bar_idx = int(bar_pos) % len(CHORD_PROG)
        next_idx = (bar_idx + 1) % len(CHORD_PROG)
        bar_frac = bar_pos - int(bar_pos)
        xfade = max(0.0, (bar_frac - 0.88) / 0.12)  # 0.48s smooth harmonic crossfade

        c0 = CHORD_PROG[bar_idx]
        c1 = CHORD_PROG[next_idx]

        # Warm muted documentary bass pulse (92 BPM — subtle heartbeat feel)
        beat = 0.5 + 0.5 * math.sin(two_pi * (92.0 / 60.0) * t)
        pulse_env = 0.62 + 0.38 * (beat * beat)

        # Soft air modulation
        shimmer = 0.72 + 0.28 * math.sin(two_pi * 0.22 * t)
        pad0 = (
            0.44 * math.sin(two_pi * c0[0] * t)
            + 0.26 * math.sin(two_pi * c0[1] * t + 0.3)
            + 0.18 * math.sin(two_pi * c0[2] * t)
            + 0.12 * math.sin(two_pi * c0[3] * t) * shimmer
        )
        if xfade > 0.0:
            pad1 = (
                0.44 * math.sin(two_pi * c1[0] * t)
                + 0.26 * math.sin(two_pi * c1[1] * t + 0.3)
                + 0.18 * math.sin(two_pi * c1[2] * t)
                + 0.12 * math.sin(two_pi * c1[3] * t) * shimmer
            )
            pad = pad0 * (1.0 - xfade) + pad1 * xfade
        else:
            pad = pad0

        # Tiny deterministic warm studio room-tone floor
        seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
        noise = ((seed / 0x7FFFFFFF) * 2.0) - 1.0
        music_sample = (pad * pulse_env * bed_volume + noise * 0.0018) * env
        struct.pack_into("<h", music_buf, i * 2, _clamp16(music_sample))

        # Synthesize rich procedural foley cues on the separate SFX stem
        sfx_sample = 0.0
        for ts, kind, cdur in cues:
            dt = t - ts
            if 0.0 <= dt <= cdur:
                if kind == "boom":
                    freq = 128.0 * math.exp(-dt * 6.8) + 36.0
                    hit_env = math.exp(-dt * 7.5)
                    sfx_sample += math.sin(two_pi * freq * dt) * hit_env * sfx_volume * 0.95
                elif kind == "stamp":
                    # Heavy rubber stamp slam: low thud + crisp transient snap
                    freq = 155.0 * math.exp(-dt * 11.0) + 42.0
                    thud = math.sin(two_pi * freq * dt) * math.exp(-dt * 10.5)
                    snap = noise * math.exp(-dt * 65.0) * 0.55
                    sfx_sample += (thud + snap) * sfx_volume * 1.15
                elif kind == "riser":
                    p = dt / max(0.05, cdur)
                    freq = 180.0 + 460.0 * (p * p)
                    rise_env = (p * p) * (1.0 if p < 0.94 else (1.0 - p) / 0.06)
                    sfx_sample += (math.sin(two_pi * freq * dt) * 0.4 + noise * 0.18) * rise_env * sfx_volume * 0.55
                elif kind in {"whoosh", "slide"}:
                    w_env = math.sin(math.pi * (dt / max(0.05, cdur)))
                    tone = math.sin(two_pi * (320.0 + 220.0 * (dt / max(0.05, cdur))) * dt) * 0.16
                    sfx_sample += (noise * 0.22 + tone) * w_env * sfx_volume * 0.55
                elif kind == "marker":
                    # Highlighter felt-tip swipe
                    m_env = math.sin(math.pi * (dt / max(0.05, cdur)))
                    sw = math.sin(two_pi * (680.0 + 380.0 * (dt / max(0.05, cdur))) * dt)
                    sfx_sample += (noise * 0.16 + sw * 0.12) * m_env * sfx_volume * 0.42
                elif kind == "tick":
                    sfx_sample += math.sin(two_pi * 1150.0 * dt) * math.exp(-dt * 55.0) * sfx_volume * 0.24
                elif kind == "pop":
                    p_freq = 440.0 * math.exp(-dt * 18.0) + 180.0
                    sfx_sample += math.sin(two_pi * p_freq * dt) * math.exp(-dt * 26.0) * sfx_volume * 0.35

        struct.pack_into("<h", sfx_buf, i * 2, _clamp16(sfx_sample))

    _write_mono_wav(music_wav, music_buf)
    _write_mono_wav(sfx_wav, sfx_buf)
    return music_wav, sfx_wav


def generate_soundtrack_wav(
    episode: dict[str, Any],
    output_wav: Path,
    total_duration: float | None = None,
    bed_volume: float = 0.10,
    sfx_volume: float = 0.24,
) -> Path:
    """Create a combined ambient documentary bed + transition SFX WAV (legacy single-stem helper)."""
    music_tmp = output_wav.parent / f"_{output_wav.stem}_m.wav"
    sfx_tmp = output_wav.parent / f"_{output_wav.stem}_s.wav"
    generate_music_and_sfx_stems(
        episode=episode,
        music_wav=music_tmp,
        sfx_wav=sfx_tmp,
        total_duration=total_duration,
        bed_volume=bed_volume,
        sfx_volume=sfx_volume,
    )
    with wave.open(str(music_tmp), "rb") as wm, wave.open(str(sfx_tmp), "rb") as ws:
        m_bytes = wm.readframes(wm.getnframes())
        s_bytes = ws.readframes(ws.getnframes())
    n = min(len(m_bytes), len(s_bytes)) // 2
    out_buf = bytearray(n * 2)
    for i in range(n):
        m_val = struct.unpack_from("<h", m_bytes, i * 2)[0]
        s_val = struct.unpack_from("<h", s_bytes, i * 2)[0]
        mixed = max(-32767, min(32767, m_val + s_val))
        struct.pack_into("<h", out_buf, i * 2, mixed)
    music_tmp.unlink(missing_ok=True)
    sfx_tmp.unlink(missing_ok=True)
    return _write_mono_wav(output_wav, out_buf)
