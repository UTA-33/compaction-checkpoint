#!/usr/bin/env node
/**
 * Universal CLI for Compaction Checkpoint (IIPS)
 *
 * Usage:
 *   node src/cli.js render [--query "..."] [--root "."]
 *   node src/cli.js search "<query>" [--line "..."] [--root "."]
 *   node src/cli.js consolidate --user "..." --assistant "..." [--line "..."] [--root "."]
 */

import path from 'node:path';
import { consolidateTurn, readConsolidatedIndex } from './core/consolidator.js';
import { searchIIPS } from './core/iips.js';
import { buildCheckpoint } from './core/renderer.js';

function parseArgs(argv) {
  const args = { _: [] };
  for (let i = 0; i < argv.length; i += 1) {
    const tok = argv[i];
    if (tok.startsWith('--')) {
      const key = tok.slice(2);
      const next = argv[i + 1];
      if (next && !next.startsWith('--')) {
        args[key] = next;
        i += 1;
      } else {
        args[key] = true;
      }
    } else {
      args._.push(tok);
    }
  }
  return args;
}

const args = parseArgs(process.argv.slice(2));
const cmd = args._[0] || 'render';
const root = args.root ? path.resolve(args.root) : process.cwd();
const libraryPath = path.join(root, 'library.json');
const notesPath = path.join(root, 'notes', '接续笔记.md');
const indexPath = path.join(root, '.checkpoints', 'iips-index.json');

if (cmd === 'render') {
  const out = buildCheckpoint({
    libraryPath,
    notesPath,
    indexPath,
    query: args.query || '',
  });
  console.log(out || '(no checkpoint content)');
} else if (cmd === 'search') {
  const query = args._[1] || args.query || '';
  const index = readConsolidatedIndex(indexPath);
  const hits = searchIIPS(index, query, { line: args.line, limit: Number(args.limit) || 5 });
  console.log(JSON.stringify(hits, null, 2));
} else if (cmd === 'consolidate') {
  const res = consolidateTurn({
    workspaceRoot: root,
    line: args.line || 'default',
    userMessage: args.user || '',
    assistantMessage: args.assistant || '',
  });
  console.log(JSON.stringify(res, null, 2));
} else {
  console.error(`Unknown command: ${cmd}`);
  process.exit(1);
}
