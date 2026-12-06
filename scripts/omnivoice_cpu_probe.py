#!/usr/bin/env python3
"""Prove or disprove OmniVoice on a CPU-only GitHub runner.

Renders two short Hindi lines with different `instruct` and `speed` values so the owner can hear
whether the prosody control is worth a GPU (or a tunnel to their own machine).

Writes sample WAVs plus a JSON verdict; the workflow then sends the result to Telegram.
"""
from __future__ import annotations

import json
import os
import pathlib
import resource
import sys
import time

OUT = pathlib.Path("/tmp/omni_probe")

SAMPLES = [
    # (label, text, kwargs) - the second one is the same money sentence with a slower,
    # lower, more serious delivery, which is exactly what a story needs.
    ("natural", "आज हम बात करेंगे १% के उस नियम की, जो आपका पैसा ३७ गुना बढ़ा सकता है।", {"speed": 1.0}),
    ("storytelling", "रुकिए... सोचिए। अगर हर दिन सिर्फ़ १% बेहतर हो जाएँ, तो साल के अंत में कहाँ पहुँचेंगे?", {"speed": 0.93}),
]


def main() -> int:
    started = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    verdict: dict[str, object] = {"ok": False, "steps": []}

    def step(msg: str) -> None:
        verdict["steps"].append(msg)  # type: ignore[union-attr]
        print(msg, flush=True)

    try:
        import torch
    except Exception as exc:
        step(f"torch import failed: {exc}")
        return write(verdict)

    try:
        import soundfile as sf
        from omnivoice import OmniVoice
    except Exception as exc:
        step(f"omnivoice import failed: {exc}")
        return write(verdict)

    step(f"torch {torch.__version__} | cuda={torch.cuda.is_available()} | threads={torch.get_num_threads()}")

    model_id = os.environ.get("OMNIVOICE_MODEL", "k2-fsa/OmniVoice")
    t0 = time.time()
    try:
        model = OmniVoice.from_pretrained(model_id, device_map="cpu", dtype=torch.float32)
        step(f"model loaded in {time.time() - t0:.0f}s")
        # Record the real vocabulary so the instruct string is never guessed again.
        for attr in ("instruct_vocab", "INSTRUCT_VOCAB", "_INSTRUCT_CATEGORIES"):
            vocab = getattr(model, attr, None) or getattr(sys.modules.get(type(model).__module__), attr, None)
            if vocab:
                step(f"vocab[{attr}]: {str(vocab)[:600]}")
                break
    except Exception as exc:
        step(f"model load failed: {str(exc)[:300]}")
        return write(verdict)

    # The engine validates this string against a fixed taxonomy; "adult" is not a token, "young adult" is.
    instruct = os.environ.get("OMNIVOICE_INSTRUCT", "female, young adult, moderate pitch").strip()
    rendered: list[dict[str, object]] = []

    for label, text, extra in SAMPLES:
        t1 = time.time()
        try:
            audio = model.generate(text=text, instruct=instruct, num_step=int(os.environ.get("OMNIVOICE_STEPS", "16")), **extra)
            wav = OUT / f"{label}.wav"
            sf.write(str(wav), audio[0], 24000)
            took = time.time() - t1
            dur = float(len(audio[0])) / 24000.0
            rendered.append({"label": label, "wav": str(wav), "audio_sec": round(dur, 2), "render_sec": round(took, 1)})
            step(f"{label}: {dur:.1f}s audio in {took:.1f}s  (RTF {took / max(dur, 0.01):.2f})")
        except Exception as exc:
            step(f"{label}: render failed: {str(exc)[:250]}")

    verdict["ok"] = len(rendered) == len(SAMPLES)
    verdict["instruct"] = instruct
    verdict["rendered"] = rendered
    verdict["total_sec"] = round(time.time() - started, 1)
    verdict["peak_ram_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 0)
    return write(verdict)


def write(verdict: dict) -> int:
    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n--- verdict ---")
    print(json.dumps({k: v for k, v in verdict.items() if k != "steps"}, indent=2, ensure_ascii=False))
    return 0 if verdict.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
