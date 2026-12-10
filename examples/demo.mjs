import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { consolidateTurn, readConsolidatedIndex } from '../src/core/consolidator.js';
import { searchIIPS } from '../src/core/iips.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const demoRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'iips-demo-'));

try {
  fs.copyFileSync(path.join(__dirname, 'library.json'), path.join(demoRoot, 'library.json'));
  fs.mkdirSync(path.join(demoRoot, 'notes'), { recursive: true });
  fs.copyFileSync(path.join(__dirname, 'notes.md'), path.join(demoRoot, 'notes', '接续笔记.md'));

  console.log('=== Turn 1: 写入新实验结论并建立 IIPS 分级目录 ===');
  const t1 = consolidateTurn({
    workspaceRoot: demoRoot,
    sessionId: 'demo-01',
    line: 'A',
    userMessage: '我们用 IIPS 倒排索引做分级目录，避免长对话忘记实验边界。',
    assistantMessage: '已将实验结论写入台账并构建 L0/L1/L2 索引与 L3 归档。',
    facts: [
      { line: 'A', status: '成立', claim: '每轮结束后自动提取关键词并巩固分级目录' },
    ],
  });
  console.log('提取关键词:', t1.keywords);
  console.log('索引统计:', t1.indexStats);

  console.log('\n=== Turn 2: 下一轮对话自动“重新学习”并检索相关历史 ===');
  const t2 = consolidateTurn({
    workspaceRoot: demoRoot,
    sessionId: 'demo-01',
    line: 'exp-rag',
    userMessage: '回顾一下前面关于纯向量召回和关键词检索的结论？',
    assistantMessage: '已结合 IIPS 检索出历史阴性结论并渲染新检查点。',
  });
  console.log(t2.checkpoint);

  const index = readConsolidatedIndex(path.join(demoRoot, '.checkpoints', 'iips-index.json'));
  const hits = searchIIPS(index, '向量召回 关键词', { limit: 3 });
  console.log('\n=== IIPS 检索命中 (Top 3) ===');
  console.log(hits.map((h) => `[${h.status}] ${h.title} (score=${h.score})`).join('\n'));
} finally {
  fs.rmSync(demoRoot, { recursive: true, force: true });
}
