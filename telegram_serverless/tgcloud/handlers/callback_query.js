// handlers/callback_query.js — inline-button confirmations.
//
// A publish is irreversible (it goes public), so the destructive commands ask first and this handler
// runs them only after the owner taps the button.

import { api } from 'sdk';
import { dispatchWorkflow } from '../lib/github.js';
import { WORKFLOWS } from '../lib/config.js';
import { loadToken } from '../lib/commands.js';
import { db } from 'sdk';
import { owner_state } from '../schema.js';

export default async function (query) {
  const data = String(query.data || '');
  const chatId = String((query.message && query.message.chat && query.message.chat.id) || query.from.id);

  await api.answerCallbackQuery({ callback_query_id: query.id });

  if (!data.startsWith('confirm:')) return;

  const what = data.split(':')[1];
  const token = await loadToken(db, owner_state, chatId);
  if (!token) {
    await api.sendMessage({ chat_id: chatId, text: '🔑 Token missing — /token se set karein.' });
    return;
  }

  try {
    if (what === 'publish') {
      const url = await dispatchWorkflow(token, WORKFLOWS.factory, {
        format: 'auto',
        auto_publish: 'true',
        privacy: 'public',
      });
      await api.sendMessage({ chat_id: chatId, text: `🚀 Publish shuru\n\n${url}` });
    } else {
      await api.sendMessage({ chat_id: chatId, text: '❌ Cancel kar diya.' });
    }
  } catch (err) {
    await api.sendMessage({
      chat_id: chatId,
      text: `⚠️ Fail: ${String(err && err.message ? err.message : err).slice(0, 200)}`,
    });
  }
}
