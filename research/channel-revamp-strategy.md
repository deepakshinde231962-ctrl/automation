# Deep Explains (`@DeepExplainsOfficial`) — Forensic Audit & 30-Day Growth Turnaround Plan

**Audit Date:** 2026-11-28  
**Channel:** `Deep Explains` (`UCXZOHb0tH7LFTzpruj3i96w`) · **194 subscribers** · **13 public videos analyzed**

---

## 1. Sachayi (Observed Data): Views 2–18 Par Kyun Atke Hue Hain?

| Video (Nov 2026 & Sep 2026) | Length | Views | Key Signal |
|---|---:|---:|---|
| Hanuman Chalisa with Lyrics (Sep 27) | 3:00 | **342** | **76% of total views!** Devotional audience! |
| Joseph Murphy Part 1 (Nov 11) | 4:33 | **26** | Best finance video (contrarian curiosity hook) |
| Richest Man in Babylon Ep 8 (₹2,000 Course) | 3:43 | **18** | Concrete ₹ hook worked — but TTS spoke **"अगला दृश्य"** out loud! |
| Joseph Murphy Part 2 / Part 3 | 3:46 / 3:45 | 13 / 11 | Drop-off from "Part 2 / Part 3" |
| Babylon Ep 7 (₹30,000 after 25 yrs) | 3:56 | **12** | Concrete ₹ inflation hook worked |
| Babylon Ep 1, 2, 3, 4, 5, 6, 9 | 3:38–3:59 | **2–7** | Killed by `(Ep N)` + 3.5-min dead zone + TTS bugs (Ep 4 said **"बवासीर"** instead of **"दबासीर"**!) |

### 7 Root Causes (Directly Observed From Your Own Channel)

1. **Audience Graph Poisoning (`Hanuman Chalisa` vs Finance):**  
   Your #1 video (`DCzHdpg_RXk`, 342 views) brought devotional subscribers. Even today, YouTube's sidebar on your Babylon Ep 5 (`jE6cXyqGaqE`) recommends *Hanuman Chalisa* (9M views) and *Surah Al-Waqiah*. When you upload a finance video, YouTube tests it on those 194 devotional subscribers → they don't click → CTR crashes → impressions stop!
   - **Immediate Fix (with your approval):** Set `Hanuman Chalisa` to **Unlisted** (don't even need to delete if you want to keep memories) OR start fresh branding alignment and update the outdated Channel About description (which still only mentions Joseph Murphy!).

2. **Fatal Episode Fragmentation (`Ep 1` to `Ep 9` in 8 Days):**  
   Nobody browsing YouTube clicks `(Ep 6)` or `(Niyam 4)` from a 194-sub channel. Competitor videos recommended right next to yours (*Psychology of Money in 10 Minutes* — 640K views; *80/20 Rule Hindi* — 257K views) deliver **1 COMPLETE standalone takeaway per video**.

3. **3:38–3:59 "Dead-Zone" Video Length:**  
   - Too long to enter the **YouTube Shorts** discovery shelf (0 Shorts on your channel right now!).
   - Too short to win **Long-Form** watch-time & mid-roll revenue (sweet spot: **9–14 minutes**).

4. **Mid-Script Compliance Lecture Kills Retention:**  
   In Ep 6, 7, 8, 9, the narration repeats defensive disclaimers inside the first 20–40 seconds (*"यह भविष्यवाणी नहीं"*, *"पुणे की बाजार दर नहीं"*, *"किसी स्कीम का नाम नहीं"*). Keep your honesty & ethics — **put the legal disclaimer in the Description and a subtle 1-line screen footer**, NOT repeated 5 times in the voiceover!

5. **Unchecked TTS Pronunciation & Script Leaks:**  
   - Ep 4 (`SI_rIVo8zV4`): TTS literally said **"बवासीर की कहानी"** instead of **"दबासीर की कहानी"**!
   - Ep 8 (`V12cFB1vAGs`): TTS read **"अगला दृश्य"** (a stage direction!) out loud!
   - Ep 1/2/4/8: TTS read **"अर्काड"** as **"आर कार्ड"**.
   - **Fixed in this repo:** `src/deep_explains/qc_script.py` + `config/pronunciation_hi.json` now **automatically block rendering** if any stage direction or un-normalized pronunciation trap exists!

6. **Zero Shorts Discovery Funnel:**  
   For a <1,000-subscriber channel in 2026, **Shorts (45–55s vertical 9:16)** are the fastest organic reach engine (5.9% average engagement). Each Short should link via YouTube's **Related Video** feature to your weekly flagship 10-min video!

7. **Pure-Devanagari Bookish Titles vs Hinglish Search Behavior:**  
   Indian YouTube viewers search in Hinglish + numbers (`Credit Card Minimum Due Trap`, `Rent vs Buy India ₹50 Lakh`, `₹30,000 Salary Saving Plan`). Notice your own Ep 7 (`₹30,000`) & Ep 8 (`₹2,000`) got 4x–6x more views than abstract titles!

---

## 2. Kya Niche Change Karein ya Format Upgrade Karein? (Honest Comparison)

| Dimension | **Track A (RECOMMENDED): India Money Reality + Business/Scam Case Studies** | **Track B (Alternative Full Pivot): Hindi Real Mysteries, History & Science Docs** |
|---|---|---|
| **RPM / Monetization Value** | **Highest on YouTube** (Finance & Business earn 4x–8x more per 1K views + fintech/broker sponsorships) | Medium-Low RPM (needs 4x–5x more views for same income) |
| **View Velocity (2026 Faceless Data)** | Moderate-High once hooked on real ₹ traps, Indian scams & case studies | **Very High raw views** (Hindi Facts & Mystery median ~35K–38K views; Nature/Science breakout-friendly) |
| **Fit with `@DeepExplainsOfficial`** | **100% Natural Fit** (no rename needed!) | Fits name "Deep Explains" well too (just update banner/bio & unlist old videos) |
| **Best Visual Tool from Your 13 Repos** | **HyperFrames** (animated ₹ math, comparison charts) + **OmniVoice/VoiceStudio** | **Cinematic Skill** (corkboard/maps/archival docs) + **HyperFrames** + **FreeVideo** (if GPU) |

### Our Clear Recommendation
- **Run a disciplined 30-Day Sprint on Track A first** (3 high-hook Hindi Shorts/week + 1 standalone 10-min India Money/Case-Study Deep-Dive/week, ZERO "Ep N" titles, ZERO TTS bugs, HyperFrames motion graphics!).
- If after **12 Shorts + 4 Flagship Videos** you still prefer chasing maximum raw mass-audience views over high-RPM finance, switch the single `CHANNEL_PROFILE` config in `.env` to `config/channel_profiles/deep-explains-mystery.json` (Track B is already built into this repo!).

---

## 3. Immediate Action Checklist (No Uploads Without Your Approval!)

1. **Channel Hygiene (Manual in YouTube Studio when you're ready):**
   - Unlist `Hanuman Chalisa with Lyrics` (`DCzHdpg_RXk`) so YouTube stops mixing devotional & finance viewers.
   - Update Channel About bio to focus on **India Money Reality, Business Case Studies & Practical Hindi Explainers** (remove Joseph Murphy-only copy).
   - Keep `Babylon Ep 1–9` grouped into a single Playlist (`The Richest Man in Babylon — Complete Hindi Series`) instead of making more mini-episodes.
2. **Switch Cadence from Daily 3.5-Min → Weekly High-Impact System:**
   - **Mon / Wed / Fri:** 1 high-retention **45–55s Hindi Short** (9:16 HyperFrames kinetic graphics + ₹ visual shock in first 2 seconds).
   - **Sunday:** 1 flagship **9–14 min Standalone Deep-Dive** (16:9 HyperFrames + Cinematic Skill documentary style).
3. **Never Publish Without Automated QC + Your Explicit Approval:**
   - Every episode passes `deep-explains qc` (checks hook, pronunciation, zero leaked stage directions, zero `Ep N` title traps, duration sweet spot).
   - Every upload stays **LOCKED** until you inspect the rendered preview and explicitly approve that exact video.
