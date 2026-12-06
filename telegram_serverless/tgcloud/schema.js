import { table, integer, text } from 'sdk/db';

// One row per owner: the chat we answer, plus the last reply we sent so a retried update
// never double-posts. Telegram redelivers updates when a handler is slow, and a duplicate
// "/publish" would dispatch the factory twice.
export const owner_state = table('owner_state', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chat_id: text('chat_id').notNull(),
  last_update_id: integer('last_update_id'),
  last_reply: text('last_reply'),
});

// Audit trail of every command we acted on: who asked, what we did, whether GitHub accepted it.
export const command_log = table('command_log', {
  id: integer('id').primaryKey({ autoIncrement: true }),
  chat_id: text('chat_id').notNull(),
  command: text('command').notNull(),
  outcome: text('outcome').notNull(),
  detail: text('detail'),
});
