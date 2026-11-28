"""Procedural, 100% Royalty-Free / YPP-Safe Sound Design & Tension Bed Generator.

Synthesizes subtle documentary pulse music + scene-transition whoosh/impact SFX
using pure Python stdlib (`math`, `struct`, `wave`). Zero copyrighted samples,
zero third-party licensing risk for YouTube Partner Program (YPP) monetization.
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from typing import Any

SAMPLE_RATE = 44100


def _clamp16(val: float) -> int:
    return max(-32767, min(32767, int(val * 32767.0)))


def generate_soundtrack_wav(
    episode: dict[str, Any],
    output_wav: Path,
    total_duration: float | None = None,
    bed_volume: float = 0.09,
    sfx_volume: float = 0.24,
) -> Path:
    """Create a subtle ambient documentary bed + scene-synced transition SFX WAV."""
    scenes = episode.get("scenes", [])
    dur = total_duration or max((float(s.get("end", 0.0)) for s in scenes), default=30.0)
    dur = max(2.0, float(dur))
    num_samples = int(dur * SAMPLE_RATE)

    # Pre-compute scene transition events
    transitions: list[tuple[float, str]] = []
    for idx, scene in enumerate(scenes):
        t0 = float(scene.get("start", 0.0))
        layout = str(scene.get("layout", ""))
        if idx == 0:
            transitions.append((0.05, "hook_hit"))
        elif layout == "stamp_alert":
            transitions.append((t0 + 0.12, "stamp"))
        else:
            transitions.append((t0, "whoosh"))

    # Subtle minor-key documentary chord frequencies (D minor atmospheric drone)
    # D2=73.42, A2=110.0, D3=146.83, F3=174.61, A3=220.0
    two_pi = 2.0 * math.pi
    buf = bytearray(num_samples * 2)

    # Fast deterministic LCG noise for whoosh SFX (no random module overhead)
    seed = 133742

    for i in range(num_samples):
        t = i / SAMPLE_RATE

        # Fade-in 0.4s, fade-out 0.8s
        env = 1.0
        if t < 0.4:
            env = t / 0.4
        elif t > dur - 0.8:
            env = max(0.0, (dur - t) / 0.8)

        # Warm documentary pulse (100 BPM subtle throb)
        beat = 0.5 + 0.5 * math.sin(two_pi * (100.0 / 60.0) * t)
        pulse_env = 0.55 + 0.45 * (beat * beat)

        pad = (
            0.42 * math.sin(two_pi * 73.42 * t)
            + 0.26 * math.sin(two_pi * 110.0 * t + 0.4)
            + 0.18 * math.sin(two_pi * 146.83 * t)
            + 0.14 * math.sin(two_pi * 174.61 * t) * (0.6 + 0.4 * math.sin(two_pi * 0.25 * t))
        )
        sample = pad * bed_volume * pulse_env * env

        # Add synthesized SFX near transition timestamps
        for ts, kind in transitions:
            dt = t - ts
            if 0.0 <= dt <= 0.35:
                if kind in {"hook_hit", "stamp"}:
                    # Punchy cinematic sub-drop (130Hz -> 42Hz)
                    freq = 130.0 * math.exp(-dt * 7.5) + 38.0
                    hit_env = math.exp(-dt * 11.0)
                    sample += math.sin(two_pi * freq * dt) * hit_env * sfx_volume * (1.2 if kind == "stamp" else 0.9)
                else:
                    # Soft filtered air whoosh + gentle tick
                    seed = (1103515245 * seed + 12345) & 0x7FFFFFFF
                    noise = ((seed / 0x7FFFFFFF) * 2.0) - 1.0
                    whoosh_env = math.sin(math.pi * (dt / 0.28)) if dt <= 0.28 else 0.0
                    tick = math.sin(two_pi * 520.0 * dt) * math.exp(-dt * 28.0)
                    sample += (noise * 0.14 * whoosh_env + tick * 0.35) * sfx_volume * 0.6

        struct.pack_into("<h", buf, i * 2, _clamp16(sample))

    output_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(buf))
    return output_wav
