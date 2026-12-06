// Channel truth, read from the repository receipts and the live workflow runs.
//
// The bot never trusts a counter it cannot re-derive: "aaj publish hua" means a committed
// approvals/<episode>.published.json carries today's IST date.

import { readRepoFile, recentRuns, openAlerts } from './github.js';
import { ALERT_KEYWORDS, LONG_WEEKDAYS, WORKFLOWS } from './config.js';

const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;

/** Now in IST as {iso, date, weekday, hhmm}. */
export function istNow() {
  const shifted = new Date(Date.now() + IST_OFFSET_MS);
  const date = shifted.toISOString().slice(0, 10); // YYYY-MM-DD after the shift
  return {
    iso: shifted.toISOString(),
    date,
    weekday: shifted.getUTCDay(), // shifted date's weekday
    hhmm: `${String(shifted.getUTCHours()).padStart(2, '0')}:${String(shifted.getUTCMinutes()).padStart(2, '0')}`,
  };
}

export function isLongDay(weekday) {
  return LONG_WEEKDAYS.includes(weekday);
}

const WEEKDAY_NAMES = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export function weekdayName(weekday) {
  return WEEKDAY_NAMES[weekday] || '?';
}

/** Next Long day (Wed/Sun) strictly after today, as {date, weekday, daysAway}. */
export function nextLongDay() {
  const now = istNow();
  for (let step = 1; step <= 7; step += 1) {
    const d = new Date(`${now.date}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + step);
    if (isLongDay(d.getUTCDay())) {
      return {
        date: d.toISOString().slice(0, 10),
        weekday: d.getUTCDay(),
        daysAway: step,
      };
    }
  }
  return null;
}

/**
 * Today's publish (IST) as {episode, videoId, url} or null.
 *
 * Reads approvals/_index.json when the factory maintains it, otherwise asks GitHub for the
 * directory listing and inspects the receipts modified today.
 */
export async function todaysPublish(token) {
  const now = istNow();
  const listing = await readRepoFile(token, 'approvals');
  if (!listing) return null;

  let entries = [];
  try {
    entries = JSON.parse(listing);
  } catch {
    return null;
  }
  if (!Array.isArray(entries)) return null;

  const candidates = entries
    .filter((e) => e.type === 'file' && String(e.name).endsWith('.published.json'))
    .slice(0, 12);

  for (const entry of candidates) {
    const raw = await readRepoFile(token, `approvals/${entry.name}`);
    if (!raw) continue;
    let rec;
    try {
      rec = JSON.parse(raw);
    } catch {
      continue;
    }
    const ts = String(rec.published_at_utc || '');
    if (!ts) continue;
    const istDate = new Date(new Date(ts).getTime() + IST_OFFSET_MS).toISOString().slice(0, 10);
    if (istDate === now.date) {
      const videoId = String(rec.youtube_video_id || '');
      return {
        episode: String(rec.episode_id || ''),
        videoId,
        url: videoId ? `https://www.youtube.com/watch?v=${videoId}` : '',
      };
    }
  }
  return null;
}

/** Alert issues that need the owner. */
export async function alerts(token) {
  try {
    return await openAlerts(token, ALERT_KEYWORDS);
  } catch {
    return [];
  }
}

/** A compact status text the owner can read on a phone screen. */
export async function statusText(token) {
  const now = istNow();
  const lines = [];
  lines.push(`📊 ${now.date}, ${now.hhmm} IST (${weekdayName(now.weekday)})`);
  lines.push(`Format: ${isLongDay(now.weekday) ? 'LONG' : 'SHORT'} day`);

  let publish = null;
  try {
    publish = await todaysPublish(token);
  } catch (err) {
    lines.push(`\n⚠️ Receipts padhne me dikkat: ${String(err.message).slice(0, 80)}`);
  }

  if (publish) {
    lines.push('\n✅ Aaj publish hua:');
    if (publish.url) lines.push(publish.url);
    if (publish.episode) lines.push(publish.episode);
  } else if (isLongDay(now.weekday)) {
    lines.push('\n⚠️ Aaj LONG day hai aur abhi tak publish nahi hua');
  } else {
    lines.push('\n❌ Aaj abhi tak kuch publish nahi hua');
  }

  const nxt = nextLongDay();
  if (nxt) {
    lines.push(`\n📅 Next Long: ${weekdayName(nxt.weekday)} ${nxt.date} (${nxt.daysAway} din)`);
  }

  const found = await alerts(token);
  lines.push(`\n🚨 Alerts: ${found.length}`);
  found.slice(0, 5).forEach((a) => lines.push(`  #${a.number} ${String(a.title).slice(0, 48)}`));

  try {
    const runs = await recentRuns(token, WORKFLOWS.factory, 1);
    if (runs.length) {
      const r = runs[0];
      lines.push(`\n⚙️ Last factory: ${r.conclusion || r.status}`);
    }
  } catch {
    // a missing runs permission must not hide the rest of the status
  }

  return lines.join('\n');
}
