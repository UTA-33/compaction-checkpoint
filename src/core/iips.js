/**
 * IIPS Engine: Inverted Index + Hierarchical Directory + Progressive Scoring
 *
 * Builds a 4-tier hierarchical directory:
 *   L0: Global workspace summary & line counts
 *   L1: Per-line / per-topic directory nodes with top keywords
 *   L2: Individual checkpoint / fact / turn nodes with extracted keywords
 *   L3: Raw archived JSONL turn pointers (filePath + lineNumber)
 *
 * Provides deterministic, zero-LLM keyword extraction (CN + EN) and
 * BM25-style + epistemic-status-weighted retrieval.
 */

import fs from 'node:fs';
import path from 'node:path';
import { normalizeProject } from './codec.js';

const STOP_WORDS = new Set([
  'the', 'and', 'for', 'with', 'that', 'this', 'from', 'into', 'your', 'have',
  'are', 'was', 'were', 'not', 'but', 'can', 'will', 'all', 'use', 'using',
  '的', '了', '在', '是', '我', '有', '和', '就', '不', '人', '都', '一', '一个',
  '上', '也', '很', '到', '说', '要', '去', '你', '会', '着', '没有', '看', '好',
  '自己', '这', '那', '把', '被', '让', '给', '对', '中', '里', '然后', '怎么',
  '什么', '可以', '还是', '一下', '这个', '那个', '我们', '他们',
]);

const STATUS_BOOST = {
  '阴性': 1.35,   // Prevent repeating disproved paths
  '成立': 1.2,    // Verified facts
  '边缘': 1.15,   // Needs attention
  '未验证': 1.0,
};

/**
 * Extract normalized Chinese & English keywords from arbitrary text.
 * Uses word tokens for ASCII/alphanumeric terms and 2-char bigrams + CJK runs for Chinese.
 */
export function extractKeywords(text, maxKeywords = 16) {
  if (!text) return [];
  const raw = String(text).toLowerCase();
  const freq = new Map();

  // 1. ASCII / code / identifier tokens (e.g., iips, jsonl, mcp_server, v0.5)
  const asciiMatches = raw.match(/[a-z0-9][a-z0-9_.-]{1,31}/g) || [];
  for (const tok of asciiMatches) {
    const clean = tok.replace(/^[._-]+|[._-]+$/g, '');
    if (clean.length < 2 || STOP_WORDS.has(clean)) continue;
    freq.set(clean, (freq.get(clean) || 0) + 2);
  }

  // 2. CJK contiguous runs -> extract 2-char and 3-char sliding terms for recall
  const cjkRuns = raw.match(/[\u4e00-\u9fff]{2,}/g) || [];
  for (const run of cjkRuns) {
    if (run.length <= 4 && !STOP_WORDS.has(run)) {
      freq.set(run, (freq.get(run) || 0) + 2);
    }
    for (let i = 0; i <= run.length - 2; i += 1) {
      const bi = run.slice(i, i + 2);
      if (!STOP_WORDS.has(bi)) {
        freq.set(bi, (freq.get(bi) || 0) + 1);
      }
      if (i <= run.length - 3) {
        const tri = run.slice(i, i + 3);
        if (!STOP_WORDS.has(tri)) {
          freq.set(tri, (freq.get(tri) || 0) + 1.5);
        }
      }
    }
  }

  return [...freq.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, maxKeywords)
    .map(([kw]) => kw);
}

/**
 * Build an empty IIPS index structure.
 */
export function emptyIIPSIndex() {
  return {
    version: 1,
    updatedAt: new Date().toISOString(),
    directory: {
      L0: { totalLines: 0, totalEntries: 0, totalTurns: 0, topKeywords: [] },
      L1: {}, // lineKey -> { label, counts, entryIds, turnIds, topKeywords, summary }
      L2: {}, // nodeId -> { id, kind, line, status, title, snippet, keywords, l3Ref, createdAt }
    },
    inverted: {}, // keyword -> [ { nodeId, weight } ]
  };
}

function addToInverted(inverted, keywords, nodeId, baseWeight = 1) {
  keywords.forEach((kw, idx) => {
    if (!inverted[kw]) inverted[kw] = [];
    const positionalWeight = Math.max(0.4, baseWeight - idx * 0.04);
    const existing = inverted[kw].find((hit) => hit.nodeId === nodeId);
    if (existing) {
      existing.weight = Math.max(existing.weight, positionalWeight);
    } else {
      inverted[kw].push({ nodeId, weight: Number(positionalWeight.toFixed(3)) });
    }
  });
}

/**
 * Rebuild L0/L1/L2 directory and inverted index from project ledger + turn nodes.
 */
export function buildIIPSIndex({ project, turnNodes = [] } = {}) {
  const norm = normalizeProject(project);
  const index = emptyIIPSIndex();
  const globalKwFreq = new Map();
  const lineKwFreq = new Map();

  // Initialize L1 buckets
  for (const [lineKey, label] of Object.entries(norm.lines)) {
    index.directory.L1[lineKey] = {
      label,
      counts: { 成立: 0, 边缘: 0, 阴性: 0, 未验证: 0 },
      entryIds: [],
      turnIds: [],
      topKeywords: [],
      summary: '',
    };
    lineKwFreq.set(lineKey, new Map());
  }

  // Index L2 fact entries from library.json
  norm.entries.forEach((entry, idx) => {
    const nodeId = entry.id || `fact:${entry.line}:${idx + 1}`;
    const text = `${entry.claim} ${entry.evidence || ''}`.trim();
    const keywords = extractKeywords(text, 12);

    index.directory.L2[nodeId] = {
      id: nodeId,
      kind: 'fact',
      line: entry.line,
      status: entry.status,
      title: entry.claim,
      snippet: entry.evidence || entry.claim,
      keywords,
      l3Ref: null,
      createdAt: entry.updatedAt || index.updatedAt,
    };

    const l1 = index.directory.L1[entry.line];
    if (l1) {
      l1.counts[entry.status] = (l1.counts[entry.status] || 0) + 1;
      l1.entryIds.push(nodeId);
    }

    const lMap = lineKwFreq.get(entry.line) || new Map();
    for (const kw of keywords) {
      lMap.set(kw, (lMap.get(kw) || 0) + 1);
      globalKwFreq.set(kw, (globalKwFreq.get(kw) || 0) + 1);
    }
    lineKwFreq.set(entry.line, lMap);

    addToInverted(index.inverted, keywords, nodeId, STATUS_BOOST[entry.status] || 1);
  });

  // Index L2 turn consolidation nodes (with L3 archive pointers)
  for (const turn of turnNodes) {
    if (!turn || !turn.id) continue;
    const line = turn.line || 'default';
    if (!index.directory.L1[line]) {
      index.directory.L1[line] = {
        label: line,
        counts: { 成立: 0, 边缘: 0, 阴性: 0, 未验证: 0 },
        entryIds: [],
        turnIds: [],
        topKeywords: [],
        summary: '',
      };
      lineKwFreq.set(line, new Map());
    }

    const keywords = Array.isArray(turn.keywords) && turn.keywords.length > 0
      ? turn.keywords
      : extractKeywords(`${turn.title || ''} ${turn.snippet || ''}`, 12);

    index.directory.L2[turn.id] = {
      id: turn.id,
      kind: 'turn',
      line,
      status: turn.status || '成立',
      title: turn.title || turn.id,
      snippet: turn.snippet || '',
      keywords,
      l3Ref: turn.l3Ref || null,
      createdAt: turn.createdAt || index.updatedAt,
    };

    index.directory.L1[line].turnIds.push(turn.id);
    const lMap = lineKwFreq.get(line);
    for (const kw of keywords) {
      lMap.set(kw, (lMap.get(kw) || 0) + 1);
      globalKwFreq.set(kw, (globalKwFreq.get(kw) || 0) + 1);
    }

    addToInverted(index.inverted, keywords, turn.id, 1.05);
  }

  // Finalize L1 progressive summaries and top keywords
  for (const [lineKey, l1] of Object.entries(index.directory.L1)) {
    const lMap = lineKwFreq.get(lineKey) || new Map();
    l1.topKeywords = [...lMap.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 8)
      .map(([kw]) => kw);
    l1.summary = `${l1.label} (成立 ${l1.counts.成立} / 边缘 ${l1.counts.边缘} / 阴性 ${l1.counts.阴性} / 未验证 ${l1.counts.未验证}, 轮次 ${l1.turnIds.length})`;
  }

  // Finalize L0 global summary
  index.directory.L0 = {
    totalLines: Object.keys(index.directory.L1).length,
    totalEntries: norm.entries.length,
    totalTurns: turnNodes.length,
    topKeywords: [...globalKwFreq.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, 12)
      .map(([kw]) => kw),
  };

  return index;
}

/**
 * Retrieve top-K relevant L2 nodes for a query using IIPS inverted index + IDF + status boost.
 */
export function searchIIPS(index, query, options = {}) {
  if (!index || !index.inverted || !query) return [];
  const limit = Number(options.limit) > 0 ? Number(options.limit) : 5;
  const lineFilter = options.line ? String(options.line).trim() : null;
  const queryKeywords = extractKeywords(query, 16);
  if (queryKeywords.length === 0) return [];

  const totalDocs = Math.max(1, Object.keys(index.directory?.L2 || {}).length);
  const scores = new Map();

  for (const kw of queryKeywords) {
    const postings = index.inverted[kw];
    if (!Array.isArray(postings) || postings.length === 0) continue;
    const idf = Math.log(1 + totalDocs / postings.length);
    for (const hit of postings) {
      const node = index.directory.L2[hit.nodeId];
      if (!node) continue;
      if (lineFilter && node.line !== lineFilter) continue;
      const boost = STATUS_BOOST[node.status] || 1;
      const prev = scores.get(hit.nodeId) || 0;
      scores.set(hit.nodeId, prev + hit.weight * idf * boost);
    }
  }

  return [...scores.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([nodeId, score]) => ({
      ...index.directory.L2[nodeId],
      score: Number(score.toFixed(3)),
    }));
}

/**
 * Format the L0 -> L1 hierarchical directory for compact prompt injection.
 */
export function formatHierarchicalDirectory(index, maxChars = 420) {
  if (!index?.directory?.L1) return '';
  const lines = [];
  const l0 = index.directory.L0;
  lines.push(`L0 总览: ${l0.totalLines} 条主线 / ${l0.totalEntries} 条台账 / ${l0.totalTurns} 轮巩固 | 高频词: ${(l0.topKeywords || []).slice(0, 6).join(', ')}`);

  for (const [key, l1] of Object.entries(index.directory.L1)) {
    const kwText = l1.topKeywords.length ? ` [${l1.topKeywords.slice(0, 4).join(', ')}]` : '';
    lines.push(`- L1/${key}: ${l1.summary}${kwText}`);
  }

  const out = lines.join('\n').trim();
  return out.length <= maxChars ? out : out.slice(0, Math.max(0, maxChars - 1)).trimEnd() + '…';
}

export function loadIIPSIndex(indexPath) {
  if (!indexPath || !fs.existsSync(indexPath)) return emptyIIPSIndex();
  try {
    return JSON.parse(fs.readFileSync(indexPath, 'utf8'));
  } catch {
    return emptyIIPSIndex();
  }
}

export function saveIIPSIndex(indexPath, index) {
  fs.mkdirSync(path.dirname(indexPath), { recursive: true });
  fs.writeFileSync(indexPath, JSON.stringify(index, null, 2), 'utf8');
}
