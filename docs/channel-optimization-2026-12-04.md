# Channel Optimization — 4 Dec 2026

Autonomous optimization pass on `@deepexplainsofficial` (196 subs, 108 views, 12 public videos).
Priorities were chosen from live data, not guesswork.

---

## Why these three, in this order

| Signal | Finding |
|---|---|
| Every description opened with the same filler line | YouTube shows **that** line as the search snippet — 12 videos were ranking on nothing |
| All 6 playlists had 173–210 char blurbs | YouTube allows 5000 chars and uses playlist copy as a ranking surface. Also **never refreshed** after creation |
| FD Short = 60 views (12× channel average) | Proven demand with **no companion long video** → no watch hours, no mid-roll |

---

## 1. Search snippet (the first paragraph)

**Before** — identical on every video, zero keywords:

```
<video title>

इस वीडियो में हमने आसान हिंदी और असली भारतीय आँकड़ों (₹) के साथ पूरा गणित समझाया है — बिना किसी फालतू हाइप के।
```

**After** — topic-specific, leads with the money contrast:

```
₹10 Lakh vs ₹0 का असली गणित: ₹10 Lakh की FD पर 7% ब्याज? Inflation और Tax के बाद असल कमाई ₹0! —
पूरा हिसाब आसान हिंदी में। Indian Personal Finance, EMI, Credit Card, SIP, Salary Budgeting और Tax की
आसान व्याख्या — असली आँकड़ों (₹) के साथ, बिना किसी हाइप के।
```

Live on **12/12 videos**. Series videos additionally stopped repeating their title (YouTube already
renders the title above the description).

## 2. Playlist descriptions

| Playlist | Before | After |
|---|---|---|
| credit-card-loan-traps | 207 | **940** |
| sip-mutual-funds-wealth | 210 | **860** |
| salary-saving-budget-rules | 191 | **832** |
| tax-retirement-govt-schemes | 199 | **682** |
| insurance-scams-safety | 202 | **774** |
| money-books-psychology | 173 | **842** |

Each now carries the Hindi search terms plus a chapter-by-chapter bullet list of what the playlist
covers, with the real ₹ figures.

**Two real bugs found while doing this:**
1. Descriptions were write-once at playlist creation — improved copy could never reach YouTube.
2. After adding a refresh, a state-cache early-return made the refresh **unreachable** in production.
   Both fixed; a test now proves a stale live description gets replaced and a correct one is not rewritten.

## 3. Best Short → 11.6 min Long

The FD-inflation Short is the channel's top performer. A companion long was missing, so that demand
produced no watch hours.

Added `2027-01-long-15-fd-real-return-inflation-truth`:
- **11.63 min** (10–14 min gate respected), 1611 words, **QC 100/100**, 10 tags
- Structure: hook → gross interest → tax → inflation → 20-year FD vs SIP → 4-step decision framework

## 4. Thumbnails

All 12 videos re-rendered and re-uploaded (`Thumbnails: 12`). This was previously skipped because the
maintenance runs passed `thumbnails=false`.

---

## Verified live state

- **12/12 videos** open with the keyword snippet — audited from the live API
- **12/12 videos** carry a custom thumbnail
- **6/6 playlists** carry the new copy (682–940 chars) — audited from the live API
- Channel: 12 public videos, **12/12 finance**, 0 off-niche debris, all cat=27, hi/hi, made-for-kids=false
- Tags: 11–15 per video (requirement ≥8) · Links: 4–5 per video (0 dead ends)
- Hindi captions: present on all 7 checked videos

## Publish queue (healthy)

- **69 pending** topics → 57 Shorts + 12 Longs (~9 weeks of daily Shorts)
- Every pending long **11.47 – 12.12 min** — inside the strict 10–14 min rule
- Anti-drop stack live: 6 factory crons + watchdog at 16:07 / 19:37 IST with IST duplicate guard

## What to watch next

1. **CTR** on the three 0-view videos (`JmAEr4BMxxk`, `vZEBAAy_hc4`, `T4jKgHeelWA`) — thumbnails changed today, so give it ~7 days before judging.
2. **Search impressions** in YouTube Studio → Traffic source: Search should rise once the new snippets are indexed (2–4 weeks).
3. **The FD long** publishes after the queued longs; compare its retention to the 11–12 min masters already live.
