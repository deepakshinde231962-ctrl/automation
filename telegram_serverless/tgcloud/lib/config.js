// Repo coordinates. No secrets here — the GitHub token lives in the bot's SQLite store.
export const REPO = 'deepakshinde231962-ctrl/automation';

// Long days (IST): Wednesday and Sunday. The factory publishes a Long on these days.
export const LONG_WEEKDAYS = [3, 0]; // JS getDay(): 0 = Sunday, 3 = Wednesday

// Which workflow answers which command.
export const WORKFLOWS = {
  factory: 'daily-content-factory.yml',
  tokenCheck: 'token-check.yml',
  watchdog: 'publish-watchdog.yml',
  audit: 'audit-description-line1.yml',
};

// Issue-title keywords that mean "the owner must act".
export const ALERT_KEYWORDS = ['TOKEN', 'WATCHDOG', 'PUBLISH FAILED', 'AUTH', '[ALERT]'];
