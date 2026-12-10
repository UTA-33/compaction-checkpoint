/**
 * Universal Knowledge-Base Codec for Compaction Checkpoints
 * Zero-dependency JSON normalizer and compact digest formatter.
 *
 * Supports arbitrary research/workstream line keys (not hardcoded to A-D)
 * while preserving explicit epistemic status layering:
 *   verified (成立) | borderline (边缘) | negative (阴性) | unverified (未验证)
 */

export const STATUS_MAP = new Map([
  ['成立', '成立'],
  ['verified', '成立'],
  ['confirmed', '成立'],
  ['pass', '成立'],
  ['边缘', '边缘'],
  ['borderline', '边缘'],
  ['partial', '边缘'],
  ['阴性', '阴性'],
  ['negative', '阴性'],
  ['rejected', '阴性'],
  ['failed', '阴性'],
  ['未验证', '未验证'],
  ['unverified', '未验证'],
  ['pending', '未验证'],
  ['open', '未验证'],
]);

export function normalizeStatus(raw) {
  if (!raw) return '未验证';
  const key = String(raw).trim().toLowerCase();
  return STATUS_MAP.get(key) ?? STATUS_MAP.get(String(raw).trim()) ?? '未验证';
}

export function normKey(raw) {
  return String(raw ?? '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ' ');
}

export function emptyProject(defaultLines = {}) {
  return {
    version: 1,
    lines: { ...defaultLines },
    entries: [],
  };
}

/**
 * Normalize an arbitrary project knowledge-base JSON object.
 * Dynamically preserves all line keys defined in `raw.lines` or referenced by `raw.entries`.
 */
export function normalizeProject(raw) {
  if (!raw || typeof raw !== 'object') {
    return emptyProject();
  }

  const lines = {};
  if (raw.lines && typeof raw.lines === 'object' && !Array.isArray(raw.lines)) {
    for (const [key, val] of Object.entries(raw.lines)) {
      const k = String(key).trim();
      if (!k) continue;
      lines[k] = typeof val === 'string' ? val.trim() : String(val?.name ?? val?.title ?? k);
    }
  }

  const seen = new Set();
  const entries = [];
  const rawEntries = Array.isArray(raw.entries) ? raw.entries : [];

  for (const item of rawEntries) {
    if (!item || typeof item !== 'object') continue;
    const claim = String(item.claim ?? item.title ?? item.summary ?? '').trim();
    if (!claim) continue;

    const line = String(item.line ?? item.track ?? 'default').trim() || 'default';
    if (!(line in lines)) {
      lines[line] = line === 'default' ? 'Default' : line;
    }

    const status = normalizeStatus(item.status);
    const dedupKey = `${line}::${normKey(claim)}`;
    if (seen.has(dedupKey)) continue;
    seen.add(dedupKey);

    entries.push({
      id: item.id ? String(item.id).trim() : undefined,
      line,
      status,
      claim,
      evidence: item.evidence ? String(item.evidence).trim() : undefined,
      updatedAt: item.updatedAt ? String(item.updatedAt).trim() : undefined,
    });
  }

  return {
    version: Number(raw.version) || 1,
    lines,
    entries,
  };
}

/**
 * Format a compact per-line status digest + unresolved items within `maxChars`.
 */
export function projectDigest(project, options = {}) {
  const maxChars = Number(options.maxChars) > 0 ? Number(options.maxChars) : 480;
  const maxOpen = Number(options.maxOpen) > 0 ? Number(options.maxOpen) : 5;
  const norm = normalizeProject(project);

  const byLine = new Map();
  for (const key of Object.keys(norm.lines)) {
    byLine.set(key, { verified: 0, borderline: 0, negative: 0, unverified: 0 });
  }

  const openItems = [];
  const negativeItems = [];

  for (const entry of norm.entries) {
    if (!byLine.has(entry.line)) {
      byLine.set(entry.line, { verified: 0, borderline: 0, negative: 0, unverified: 0 });
    }
    const counts = byLine.get(entry.line);
    if (entry.status === '成立') counts.verified += 1;
    else if (entry.status === '边缘') {
      counts.borderline += 1;
      openItems.push(entry);
    } else if (entry.status === '阴性') {
      counts.negative += 1;
      negativeItems.push(entry);
    } else {
      counts.unverified += 1;
      openItems.push(entry);
    }
  }

  const lineSummary = [];
  for (const [lineKey, counts] of byLine.entries()) {
    const label = norm.lines[lineKey] || lineKey;
    const total = counts.verified + counts.borderline + counts.negative + counts.unverified;
    if (total === 0) continue;
    lineSummary.push(
      `- ${label}: 成立 ${counts.verified} / 边缘 ${counts.borderline} / 阴性 ${counts.negative} / 未验证 ${counts.unverified}`
    );
  }

  const openLines = openItems
    .slice(0, maxOpen)
    .map((e) => `- [${e.line}][${e.status}] ${e.claim}`);

  const negativeLines = negativeItems
    .slice(0, 3)
    .map((e) => `- [${e.line}][阴性/勿重踩] ${e.claim}`);

  const blocks = [];
  if (lineSummary.length > 0) {
    blocks.push('### 研究台账概览\n' + lineSummary.join('\n'));
  }
  if (openLines.length > 0) {
    blocks.push('### 待验证 / 边缘项\n' + openLines.join('\n'));
  }
  if (negativeLines.length > 0) {
    blocks.push('### 已否决 / 勿重复尝试\n' + negativeLines.join('\n'));
  }

  const joined = blocks.join('\n\n').trim();
  if (joined.length <= maxChars) return joined;
  return joined.slice(0, Math.max(0, maxChars - 1)).trimEnd() + '…';
}
