// Every command resolves to either a GitHub dispatch or a live state read.
// Keep this table small: a phone-typed /command must stay predictable.

import { dispatchWorkflow, recentRuns } from './github.js';
import { statusText, istNow, isLongDay, nextLongDay, weekdayName, todaysPublish } from './channel.js';
import { WORKFLOWS } from './config.js';

export const HELP_TEXT = [
  '🤖 Deep Explains bot',
  '',
  '/status  — aaj ka publish, alerts, next Long',
  '/video   — aaj ke video ka link',
  '/long    — next Long day aur plan',
  '/publish — factory turant chalao',
  '/check   — token check (auth zinda hai?)',
  '/audit   — saare videos ka description line 1',
  '/token   — GitHub token set karo (sirf ek baar, private chat me)',
  '/help    — ye list',
].join('\n');

/**
 * /token <github_pat>
 *
 * The runtime has no environment variables, so the bot needs somewhere to keep the GitHub token.
 * Telegram delivers it, we store it in SQLite and delete the message immediately.
 */
export async function handleTokenCommand(db, table, message, arg) {
  const chatId = String(message.chat.id);
  const value = String(arg || '').trim();
  if (!value) {
    return {
      reply: 'Usage: /token ghp_xxx\n\nEk fine-grained PAT chahiye with: Actions (read+write), Contents (read), Issues (read).',
      redact: false,
    };
  }
  if (!/^(ghp_|github_pat_)/.test(value)) {
    return { reply: '❌ Ye GitHub token jaisa nahi lagta (ghp_... ya github_pat_... hona chahiye).', redact: false };
  }

  // Store it, replacing any previous token for this chat.
  await db.delete(table).where(table.chat_id, '=', chatId).run();
  await db.insert(table).values({ chat_id: chatId, last_reply: value }).run();
  return {
    reply: '✅ GitHub token save ho gaya aur aapka message delete kar diya.\n\nAb /status try karein.',
    redact: true, // handler deletes the original message
  };
}

/** Load the stored GitHub token for a chat, or null. */
export async function loadToken(db, table, chatId) {
  const rows = await db.select().from(table).where(table.chat_id, '=', String(chatId)).limit(1).all();
  const row = rows && rows[0];
  return row && row.last_reply ? String(row.last_reply) : null;
}

export async function runCommand(name, ctx) {
  const { db, table, message, token, arg } = ctx;

  switch (name) {
    case 'start':
    case 'help':
      return { reply: HELP_TEXT };

    case 'status':
      return { reply: await statusText(token) };

    case 'video': {
      const found = await todaysPublish(token);
      if (!found || !found.url) return { reply: '❌ Aaj koi video publish nahi hua abhi.' };
      return { reply: `🎬 Aaj ka video\n${found.url}\n\n${found.episode}` };
    }

    case 'long': {
      const now = istNow();
      const nxt = nextLongDay();
      const today = isLongDay(now.weekday);
      const found = await todaysPublish(token);
      const lines = [
        `${weekdayName(now.weekday)} ${now.date} — ${today ? 'LONG day hai' : 'Long day nahi'}`,
        today
          ? found
            ? `✅ Aaj ka Long live: ${found.url}`
            : '⚠️ Aaj ka Long abhi publish nahi hua'
          : '',
        nxt ? `📅 Next Long: ${weekdayName(nxt.weekday)} ${nxt.date} (${nxt.daysAway} din)` : '',
      ];
      return { reply: lines.filter(Boolean).join('\n') };
    }

    case 'publish': {
      const url = await dispatchWorkflow(token, WORKFLOWS.factory, {
        format: 'auto',
        auto_publish: 'true',
        privacy: 'public',
      });
      return { reply: `🚀 Factory dispatch ho gaya\n\nProgress: ${url}` };
    }

    case 'check': {
      const url = await dispatchWorkflow(token, WORKFLOWS.tokenCheck, {});
      return { reply: `🔍 Token check chalu\n\nVerdict: ${url}` };
    }

    case 'audit': {
      const url = await dispatchWorkflow(token, WORKFLOWS.audit, {});
      return { reply: `🔎 Description audit chalu\n\n${url}` };
    }

    default:
      return { reply: `❓ Samajh nahi aaya: /${name}\n\n${HELP_TEXT}` };
  }
}
