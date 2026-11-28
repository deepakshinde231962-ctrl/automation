---
name: hindi-script-craft
description: Retention-first Hindi/Hinglish storytelling rules for Deep Explains Shorts (42-56s) and Flagship Long-Form (9-14m). Prevents compliance-bloat, TTS mispronunciation bugs, and low-CTR titles.
---

# Hindi Script Craft Skill (`Deep Explains`)

## Hard Rules (Enforced Automatically by `src/deep_explains/qc_script.py`)

1. **First 3 Seconds = Conflict + Concrete Number:**
   - Start with a painful Indian real-life rupee/decision shock (e.g., *"₹60,000 का Credit Card बिल — ₹3,000 भरे, पर कर्ज़ सिर्फ़ ₹900 घटा!"*).
   - NEVER open with *"स्वागत है"*, *"आज की वीडियो में हम देखेंगे"*, or a legal disclaimer.
2. **Disclaimer Placement Rule:**
   - Put educational/SEBI/RBI disclaimers in the **YouTube Description** and a subtle bottom caption strip — NEVER interrupt narration every 20 seconds with defensive caveats.
3. **No Episode Fragmentation:**
   - Every title must stand 100% on its own. Ban `(Ep 5)`, `(Niyam 4)`, `(Part 2)` from titles.
4. **Duration Discipline:**
   - **YouTube Shorts:** 42–56 seconds (~105–145 spoken Hindi words), 9:16 vertical, visual cut every 3–5 seconds.
   - **Flagship Long-Form:** 9–14 minutes (~1,350–2,100 spoken Hindi words), 16:9 horizontal, story arc + case study + Indian rupee math + actionable takeaway.
   - **Ban the 2–6 minute horizontal dead zone.**
5. **Pronunciation & Stage-Direction Safety:**
   - Never leave `[SCENE]`, `अगला दृश्य`, `[SFX]`, or bracketed stage cues inside narration text.
   - Run `python3 -m deep_explains qc <episode_dir>` before TTS rendering to apply `config/pronunciation_hi.json` and verify zero mispronunciation traps.
