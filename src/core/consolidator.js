/**
 * Per-Turn Progressive Consolidation ("Re-learning Loop")
 *
 * After each conversation turn:
 *   1. Archives the raw turn to L3 JSONL (fail-closed if archive fails).
 *   2. Extracts keywords and creates/updates an L2 turn node.
 *   3. Optionally appends newly verified/negative facts to library.json.
 *   4. Rebuilds the L0/L1/L2 IIPS directory & inverted index.
 *   5. Renders an updated deterministic checkpoint so the next turn starts
 *      having "re-learned" and consolidated all prior context.
 */

import fs from 'node:fs';
import path from 'node:path';
import { normalizeProject, normalizeStatus, normKey } from './codec.js';
import { archiveMessages } from './archive.js';
import { buildIIPSIndex, extractKeywords, loadIIPSIndex, saveIIPSIndex } from './iips.js';
import { buildCheckpoint } from './renderer.js';

function readJsonSafe(filePath, fallback) {
  if (!filePath || !fs.existsSync(filePath)) return fallback;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch {
    return fallback;
  }
}

function writeJsonSafe(filePath, data) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2), 'utf8');
}

/**
 * Consolidate one completed conversation turn into L3 archive + L2/L1/L0 IIPS index + checkpoint.
 */
export function consolidateTurn({
  sessionId = 'default',
  line = 'default',
  userMessage = '',
  assistantMessage = '',
  facts = [],
  workspaceRoot,
  libraryPath,
  notesPath,
  indexPath,
  turnsPath,
  archiveDir,
  query = '',
} = {}) {
  const root = workspaceRoot || process.cwd();
  const resolvedLibrary = libraryPath || path.join(root, 'library.json');
  const resolvedNotes = notesPath || path.join(root, 'notes', '接续笔记.md');
  const resolvedIndex = indexPath || path.join(root, '.checkpoints', 'iips-index.json');
  const resolvedTurns = turnsPath || path.join(root, '.checkpoints', 'turns.json');
  const resolvedArchive = archiveDir || path.join(root, 'archive', 'checkpoints');

  const turnMessages = [];
  if (userMessage) turnMessages.push({ role: 'user', content: userMessage });
  if (assistantMessage) turnMessages.push({ role: 'assistant', content: assistantMessage });

  // 1. Archive raw turn to L3 JSONL first (fail-closed)
  const archived = archiveMessages({
    messages: turnMessages,
    archiveDir: resolvedArchive,
    sessionId,
  });
  if (!archived.ok) {
    return { ok: false, error: archived.error };
  }

  // 2. Load & optionally update library.json with newly distilled facts
  const rawProject = readJsonSafe(resolvedLibrary, { version: 1, lines: {}, entries: [] });
  const project = normalizeProject(rawProject);

  if (Array.isArray(facts) && facts.length > 0) {
    const byKey = new Map();
    project.entries.forEach((e, idx) => byKey.set(`${e.line}::${normKey(e.claim)}`, idx));

    for (const f of facts) {
      if (!f || !f.claim) continue;
      const fLine = String(f.line || line || 'default').trim();
      if (!(fLine in project.lines)) {
        project.lines[fLine] = fLine;
      }
      const status = normalizeStatus(f.status);
      const key = `${fLine}::${normKey(f.claim)}`;
      if (byKey.has(key)) {
        const idx = byKey.get(key);
        project.entries[idx].status = status;
        if (f.evidence) project.entries[idx].evidence = String(f.evidence).trim();
        project.entries[idx].updatedAt = new Date().toISOString();
      } else {
        const entry = {
          id: f.id || `f-${Date.now()}-${project.entries.length + 1}`,
          line: fLine,
          status,
          claim: String(f.claim).trim(),
          evidence: f.evidence ? String(f.evidence).trim() : undefined,
          updatedAt: new Date().toISOString(),
        };
        byKey.set(key, project.entries.length);
        project.entries.push(entry);
      }
    }
    writeJsonSafe(resolvedLibrary, project);
  }

  // 3. Append L2 turn node
  const turnNodes = readJsonSafe(resolvedTurns, []);
  const combinedText = `${userMessage}\n${assistantMessage}`.trim();
  const keywords = extractKeywords(combinedText, 12);
  const turnNode = {
    id: `turn:${String(sessionId).slice(0, 8)}:${turnNodes.length + 1}`,
    sessionId: String(sessionId || 'default'),
    line,
    recordType: 'turn_observation',
    status: '未验证',
    verificationStatus: 'unverified',
    provenance: 'assistant',
    title: String(userMessage || assistantMessage).replace(/\s+/g, ' ').slice(0, 80),
    snippet: String(assistantMessage || userMessage).replace(/\s+/g, ' ').slice(0, 180),
    keywords,
    l3Ref: { filePath: archived.filePath, count: archived.count },
    createdAt: new Date().toISOString(),
  };
  turnNodes.push(turnNode);
  writeJsonSafe(resolvedTurns, turnNodes);

  // 4. Rebuild IIPS hierarchical directory & inverted index
  const index = buildIIPSIndex({ project, turnNodes });
  saveIIPSIndex(resolvedIndex, index);

  // 5. Render fresh deterministic checkpoint (re-learned view)
  const checkpoint = buildCheckpoint({
    messages: turnMessages,
    libraryPath: resolvedLibrary,
    notesPath: resolvedNotes,
    indexPath: resolvedIndex,
    query: query || userMessage,
  });

  return {
    ok: true,
    turnId: turnNode.id,
    keywords,
    archiveFile: archived.filePath,
    indexStats: index.directory.L0,
    checkpoint,
  };
}

/**
 * Helper to load existing index without mutating state.
 */
export function readConsolidatedIndex(indexPath) {
  return loadIIPSIndex(indexPath);
}
