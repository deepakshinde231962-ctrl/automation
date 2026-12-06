// Thin GitHub REST client for the bot.
//
// The runtime has no environment variables and no npm packages, so the repo coordinates live in
// lib/config.js and the token arrives through the bot's own database (the owner sends it once in a
// private chat, it is stored in SQLite, and it is never echoed back).
//
// The token only needs: actions:write (dispatch workflows), contents:read (receipts), issues:read.

import { fetch } from 'sdk';
import { REPO } from './config.js';

const API = 'https://api.github.com';

function headers(token) {
  return {
    Authorization: `Bearer ${token}`,
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'deep-explains-tgcloud-bot',
  };
}

async function gh(token, path, init = {}) {
  const res = await fetch(`${API}/repos/${REPO}${path}`, {
    ...init,
    headers: { ...headers(token), ...(init.headers || {}) },
  });
  const text = await res.text();
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!res.ok) {
    const msg = body && body.message ? body.message : res.statusText;
    throw new Error(`GitHub ${res.status}: ${msg}`);
  }
  return body;
}

/** Dispatch a workflow on main. Returns the run list URL so the owner can follow progress. */
export async function dispatchWorkflow(token, workflowFile, inputs = {}) {
  await gh(token, `/actions/workflows/${encodeURIComponent(workflowFile)}/dispatches`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ref: 'main', inputs }),
  });
  return `https://github.com/${REPO}/actions/workflows/${workflowFile}`;
}

/** Read a file from the repository (receipts, config) as text. Returns null when absent. */
export async function readRepoFile(token, path) {
  const res = await fetch(`${API}/repos/${REPO}/contents/${path}`, { headers: headers(token) });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`GitHub ${res.status} reading ${path}`);
  const body = await res.json();
  if (!body || body.type !== 'file' || !body.content) return null;
  // GitHub returns base64 with newlines; decode without Buffer (not available in the V8 isolate).
  const clean = String(body.content).replace(/\s+/g, '');
  const binary = atob(clean);
  const bytes = Uint8Array.from(binary, (c) => c.charCodeAt(0));
  return new TextDecoder('utf-8').decode(bytes);
}

/** Issues whose title carries an alert keyword (token dead, watchdog miss, publish failure). */
export async function openAlerts(token, keywords) {
  const all = await gh(token, '/issues?state=open&per_page=50');
  if (!Array.isArray(all)) return [];
  return all
    .filter((i) => !i.pull_request)
    .filter((i) => keywords.some((k) => (i.title || '').includes(k)))
    .map((i) => ({ number: i.number, title: i.title }));
}

/** Most recent runs of a workflow, newest first. */
export async function recentRuns(token, workflowFile, limit = 3) {
  const data = await gh(
    token,
    `/actions/workflows/${encodeURIComponent(workflowFile)}/runs?per_page=${limit}`,
  );
  const runs = (data && data.workflow_runs) || [];
  return runs.map((r) => ({
    id: r.id,
    status: r.status,
    conclusion: r.conclusion,
    created_at: r.created_at,
    html_url: r.html_url,
  }));
}
