---
name: yt-research
description: Evidence-based YouTube competitor and channel audit workflow for Deep Explains. Separates observed public data from hypotheses and records explicit sampling limits.
---

# YouTube Research Skill (`Deep Explains`)

1. **Observe First, Hypothesize Second:** Record exact video URLs, publication dates, durations, views, likes, and visible recommendations with an explicit observation date. Use `null` for unavailable metrics — never invent CTR, RPM, or watch time.
2. **Audit Channel Health Before Ideation:**
   - Check for **niche/audience-graph pollution** (e.g., devotional videos mixed with finance uploads).
   - Check **duration clustering** (flag 2–6 min dead-zone horizontal uploads).
   - Check **title patterns** (flag `Ep N`, `Part N`, `Niyam N` click killers).
   - Inspect real transcripts for TTS mispronunciations or leaked stage directions.
3. **Output Artifacts:** Save structured JSON (`research/channel-audit-YYYY-MM-DD.json`) + human strategy report (`research/channel-revamp-strategy.md`) before generating any new scripts.
