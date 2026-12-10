/**
 * Archive-Before-Replace Guard
 * Persists replaced messages to JSONL before any compaction swap occurs.
 * Fail-closed: if archiving fails, returns { ok: false } so the caller
 * aborts replacement and falls back safely.
 */

import fs from 'node:fs';
import path from 'node:path';

export function archiveMessages({
  messages = [],
  archiveDir,
  sessionId = 'session',
} = {}) {
  if (!archiveDir) {
    return { ok: false, error: new Error('archiveDir is required') };
  }
  try {
    fs.mkdirSync(archiveDir, { recursive: true });
    const sid8 = String(sessionId).slice(0, 8) || 'session';
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    const filePath = path.join(archiveDir, `${sid8}-${stamp}.jsonl`);
    const lines = messages.map((m) => JSON.stringify(m)).join('\n') + (messages.length ? '\n' : '');
    fs.writeFileSync(filePath, lines, 'utf8');
    return { ok: true, filePath, count: messages.length };
  } catch (error) {
    return { ok: false, error };
  }
}
