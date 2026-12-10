/**
 * Deterministic Checkpoint Renderer (with IIPS Hierarchical Directory & Retrieval)
 *
 * Renders a complementary, zero-LLM compaction checkpoint from:
 *   1. Recent user messages (verbatim)
 *   2. IIPS L0/L1 hierarchical directory overview
 *   3. IIPS query-matched historical hits (retrieved via inverted index)
 *   4. Epistemic ledger digest (library.json)
 *   5. Markdown handoff notes (current goal + next step)
 */

import fs from 'node:fs';
import { projectDigest } from './codec.js';
import {
  buildIIPSIndex,
  formatHierarchicalDirectory,
  loadIIPSIndex,
  searchIIPS,
} from './iips.js';

const DEFAULT_NOISE_PREFIXES = [
  '<SYSTEM_MESSAGE>',
  '[SYSTEM_MESSAGE]',
  '<compacted-summary>',
];

/**
 * Extract up to `limit` recent non-noise user messages, truncated to `maxMsgChars`.
 */
export function extractRecentUserMessages(messages = [], options = {}) {
  const limit = Number(options.limit) > 0 ? Number(options.limit) : 3;
  const maxMsgChars = Number(options.maxMsgChars) > 0 ? Number(options.maxMsgChars) : 160;
  const noisePrefixes = Array.isArray(options.noisePrefixes)
    ? options.noisePrefixes
    : DEFAULT_NOISE_PREFIXES;

  const picked = [];
  for (let i = messages.length - 1; i >= 0 && picked.length < limit; i -= 1) {
    const msg = messages[i];
    if (!msg || msg.role !== 'user') continue;
    const rawText = typeof msg.content === 'string'
      ? msg.content
      : Array.isArray(msg.content)
        ? msg.content.map((p) => (typeof p === 'string' ? p : p?.text ?? '')).join('\n')
        : '';
    const trimmed = rawText.trim();
    if (!trimmed) continue;
    if (noisePrefixes.some((prefix) => trimmed.startsWith(prefix))) continue;

    const oneLine = trimmed.replace(/\s+/g, ' ');
    picked.push(
      oneLine.length > maxMsgChars
        ? oneLine.slice(0, maxMsgChars - 1).trimEnd() + '…'
        : oneLine
    );
  }
  return picked.reverse();
}

/**
 * Extract a Markdown section matching `headingPattern` until the next heading of same/higher level.
 */
export function extractMarkdownSection(markdown, headingPattern, maxChars = 600) {
  if (!markdown) return '';
  const regex = headingPattern instanceof RegExp
    ? headingPattern
    : new RegExp(headingPattern, 'm');
  const lines = markdown.split(/\r?\n/);

  let capturing = false;
  const out = [];
  for (const line of lines) {
    if (!capturing) {
      if (regex.test(line)) {
        capturing = true;
      }
      continue;
    }
    if (/^#{1,2}\s+/.test(line)) {
      break;
    }
    out.push(line);
  }

  const body = out.join('\n').trim();
  if (!body) return '';
  return body.length > maxChars
    ? body.slice(0, maxChars - 1).trimEnd() + '…'
    : body;
}

/**
 * Estimate total characters across replaced messages for size-guard comparison.
 */
export function estimateMessageChars(messages = []) {
  let total = 0;
  for (const msg of messages) {
    if (!msg) continue;
    if (typeof msg.content === 'string') {
      total += msg.content.length;
    } else if (Array.isArray(msg.content)) {
      for (const part of msg.content) {
        total += typeof part === 'string' ? part.length : String(part?.text ?? '').length;
      }
    }
  }
  return total;
}

/**
 * Size guard: prevent a checkpoint from exceeding `maxRatio` of replaced content.
 */
export function checkpointFits(renderedText, replacedMessages = [], maxRatio = 0.22) {
  const shadowChars = estimateMessageChars(replacedMessages);
  if (shadowChars <= 0) return true;
  return renderedText.length <= shadowChars * maxRatio;
}

/**
 * Render a deterministic, IIPS-indexed compaction checkpoint.
 */
export function buildCheckpoint({
  messages = [],
  libraryPath,
  notesPath,
  indexPath,
  query = '',
  goalHeading = /^##\s*1[.、]\s*当前目标/,
  nextHeading = /^##\s*4[.、]\s*下一步/,
  maxDigestChars = 480,
  maxSectionChars = 600,
  maxDirectoryChars = 420,
  retrievalLimit = 4,
} = {}) {
  const sections = [];

  const recent = extractRecentUserMessages(messages);
  if (recent.length > 0) {
    sections.push('### 近期用户原话\n' + recent.map((m, idx) => `${idx + 1}. ${m}`).join('\n'));
  }

  let parsedProject = null;
  if (libraryPath && fs.existsSync(libraryPath)) {
    try {
      parsedProject = JSON.parse(fs.readFileSync(libraryPath, 'utf8'));
    } catch {
      parsedProject = null;
    }
  }

  // Load persisted IIPS index or synthesize on the fly from library.json
  let index = null;
  if (indexPath && fs.existsSync(indexPath)) {
    index = loadIIPSIndex(indexPath);
  } else if (parsedProject) {
    index = buildIIPSIndex({ project: parsedProject });
  }

  if (index) {
    const dirText = formatHierarchicalDirectory(index, maxDirectoryChars);
    if (dirText) {
      sections.push('### IIPS 分级目录\n' + dirText);
    }

    const activeQuery = query || recent[recent.length - 1] || '';
    if (activeQuery) {
      const hits = searchIIPS(index, activeQuery, { limit: retrievalLimit });
      if (hits.length > 0) {
        const hitLines = hits.map((h) => {
          const kws = h.keywords?.slice(0, 4).join(', ');
          return `- [${h.line}][${h.status}] ${h.title}${kws ? ` (关键词: ${kws})` : ''}`;
        });
        sections.push('### IIPS 相关历史召回\n' + hitLines.join('\n'));
      }
    }
  }

  if (parsedProject) {
    const digest = projectDigest(parsedProject, { maxChars: maxDigestChars });
    if (digest) sections.push(digest);
  }

  if (notesPath && fs.existsSync(notesPath)) {
    try {
      const md = fs.readFileSync(notesPath, 'utf8');
      const goal = extractMarkdownSection(md, goalHeading, maxSectionChars);
      const next = extractMarkdownSection(md, nextHeading, maxSectionChars);
      if (goal) sections.push('### 当前目标\n' + goal);
      if (next) sections.push('### 下一步\n' + next);
    } catch {
      // Ignore unreadable notes file.
    }
  }

  if (sections.length === 0) return '';
  return `<compacted-summary source="deterministic-checkpoint" engine="iips">\n${sections.join('\n\n')}\n</compacted-summary>`;
}
