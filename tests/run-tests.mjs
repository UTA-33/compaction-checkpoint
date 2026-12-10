import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

import { normalizeProject, projectDigest } from '../src/core/codec.js';
import { buildIIPSIndex, extractKeywords, searchIIPS } from '../src/core/iips.js';
import { consolidateTurn } from '../src/core/consolidator.js';
import { buildCheckpoint, checkpointFits } from '../src/core/renderer.js';

test('codec supports arbitrary custom research lines beyond A-D', () => {
  const project = normalizeProject({
    lines: { 'exp-rag': 'RAG 实验线', custom2: 'Custom Line' },
    entries: [
      { line: 'exp-rag', status: '成立', claim: 'IIPS 索引有效' },
      { line: 'custom2', status: 'negative', claim: '纯随机采样无效' },
    ],
  });
  assert.equal(project.lines['exp-rag'], 'RAG 实验线');
  assert.equal(project.lines.custom2, 'Custom Line');
  assert.equal(project.entries[1].status, '阴性');

  const digest = projectDigest(project);
  assert.match(digest, /已否决 \/ 勿重复尝试/);
  assert.match(digest, /纯随机采样无效/);
});

test('iips extracts CN/EN keywords and retrieves relevant nodes with status boost', () => {
  const kws = extractKeywords('使用 IIPS 倒排索引加速长对话检查点检索');
  assert.ok(kws.includes('iips'));
  assert.ok(kws.some((k) => k.includes('倒排') || k.includes('检查点')));

  const index = buildIIPSIndex({
    project: {
      lines: { A: '主线 A', B: '主线 B' },
      entries: [
        { id: 'f1', line: 'A', status: '成立', claim: 'IIPS 倒排索引支持毫秒级检索' },
        { id: 'f2', line: 'B', status: '阴性', claim: '不要在未归档时直接替换历史消息' },
      ],
    },
  });

  assert.equal(index.directory.L0.totalLines, 2);
  const hits = searchIIPS(index, 'IIPS 倒排索引 检索');
  assert.ok(hits.length >= 1);
  assert.equal(hits[0].id, 'f1');
});

test('consolidateTurn archives L3, updates L0/L1/L2 index, and renders checkpoint', () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'iips-test-'));
  try {
    const r1 = consolidateTurn({
      workspaceRoot: tmpDir,
      sessionId: 'test-sess-1',
      line: 'core',
      userMessage: '我们先测试 IIPS 分级目录和关键词写入。',
      assistantMessage: '已建立 L0/L1/L2 分级目录与倒排索引。',
      facts: [
        { line: 'core', status: '成立', claim: 'L0-L3 分级目录测试通过' },
        { line: 'core', status: '阴性', claim: '禁止跳过归档直接覆盖上下文' },
      ],
    });
    assert.equal(r1.ok, true);
    assert.ok(fs.existsSync(r1.archiveFile));
    assert.equal(r1.indexStats.totalTurns, 1);
    assert.match(r1.checkpoint, /IIPS 分级目录/);
    assert.match(r1.checkpoint, /已否决 \/ 勿重复尝试/);

    const r2 = consolidateTurn({
      workspaceRoot: tmpDir,
      sessionId: 'test-sess-1',
      line: 'core',
      userMessage: '第二轮：确认一下上一轮学到的分级目录和归档规则。',
      assistantMessage: '已重新巩固上一轮状态。',
    });
    assert.equal(r2.ok, true);
    assert.equal(r2.indexStats.totalTurns, 2);
    assert.match(r2.checkpoint, /IIPS 相关历史召回/);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test('checkpointFits enforces size guard ratio', () => {
  const longMsgs = [{ role: 'user', content: 'x'.repeat(1000) }];
  assert.equal(checkpointFits('short', longMsgs, 0.22), true);
  assert.equal(checkpointFits('x'.repeat(300), longMsgs, 0.22), false);
});
