// handlers/message.js — the only entry point the platform calls for text messages.
//
// Flow: parse /command -> load the owner's GitHub token from our SQLite store -> act -> reply.
// Telegram redelivers an update when a handler is slow, so the same update_id is answered once.

import { api, db } from 'sdk';
import { owner_state } from '../schema.js';
import { HELP_TEXT, handleTokenCommand, loadToken, runCommand } from '../lib/commands.js';

const OWNER_CHAT = String(globalThis.TELEGRAM_OWNER_CHAT || ''); // optional lock; empty = first /token wins

function parseCommand(text) {
  const trimmed = String(text || '').trim();
  if (!trimmed.startsWith('/')) return null;
  const [head, ...rest] = trimmed.split(/\s+/);
  const name = head.slice(1).split('@')[0].toLowerCase();
  return { name, arg: rest.join(' ') };
}

export default async function (message, ctx) {
  const updateId = ctx && ctx.update ? Number(ctx.update.update_id) : 0;
  const chatId = String(message.chat.id);
  const parsed = parseCommand(message.text);

  if (!parsed) {
    // Ignore chatter; only commands drive the channel.
    return;
  }

  // ---- replay guard: same update must not dispatch twice ----
  try {
    const seen = await db
      .select()
      .from(owner_state)
      .where(owner_state.chat_id, '=', chatId)
      .limit(1)
      .all();
    const row = seen && seen[0];
    if (row && updateId && Number(row.last_update_id) === updateId) {
      return; // already answered
    }
  } catch {
    // a missing table must not block a command; /token creates the row
  }

  if (OWNER_CHAT && chatId !== OWNER_CHAT) {
    await api.sendMessage({ chat_id: message.chat.id, text: '⛔ Ye bot private hai.' });
    return;
  }

  let replyText;
  let shouldRedact = false;

  try {
    if (parsed.name === 'token') {
      const res = await handleTokenCommand(db, owner_state, message, parsed.arg);
      replyText = res.reply;
      if (res.redact) {
        shouldRedact = true;
      }
    } else {
      const token = await loadToken(db, owner_state, chatId);
      if (!token) {
        replyText =
          '🔑 Pehle GitHub token set karein:\n\n' +
          '`/token ghp_xxx`\n\n' +
          'Fine-grained PAT banaiye (Actions: read+write, Contents: read, Issues: read).\n' +
          'Token sirf is bot ke database me rahega.';
        // Send without Markdown backticks rendering issues: plain text is safer on a phone.
        replyText = replyText.replace(/`/g, '');
      } else {
        const res = await runCommand(parsed.name, {
          db,
          table: owner_state,
          message,
          token,
          arg: parsed.arg,
        });
        replyText = res.reply;
      }
    }
  } catch (err) {
    replyText = `⚠️ /${parsed.name} fail hua\n\n${String(err && err.message ? err.message : err).slice(0, 300)}`;
  }

  await api.sendMessage({
    chat_id: message.chat.id,
    text: replyText,
    disable_web_page_preview: true,
  });

  // Delete a message that carried a secret.
  if (shouldRedact) {
    try {
      await api.deleteMessage({ chat_id: message.chat.id, message_id: message.message_id });
    } catch {
      // Deletion can fail outside the 48h window or without rights; the token is already stored.
    }
  }

  // ---- remember the update ----
  try {
    const existing = await db
      .select()
      .from(owner_state)
      .where(owner_state.chat_id, '=', chatId)
      .limit(1)
      .all();
    if (existing && existing[0]) {
      await db
        .update(owner_state)
        .set({ last_update_id: updateId })
        .where(owner_state.chat_id, '=', chatId)
        .run();
    } else {
      await db.insert(owner_state).values({ chat_id: chatId, last_update_id: updateId }).run();
    }
  } catch {
    // best effort
  }
}
