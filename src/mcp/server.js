#!/usr/bin/env node
/**
 * Universal Zero-Dependency MCP Server (stdio JSON-RPC 2.0)
 *
 * Allows ANY MCP-compatible AI client (Antigravity, Claude Code, Cursor,
 * Windsurf, DSH, custom harnesses) to use IIPS checkpoints as a complementary
 * external memory & re-learning layer alongside any mainstream LLM.
 *
 * Exposed Tools:
 *   - checkpoint_consolidate_turn : Archive turn, extract keywords, rebuild L0/L1/L2 IIPS index, render checkpoint
 *   - checkpoint_search           : Search historical facts & consolidated turns via IIPS inverted index
 *   - checkpoint_render           : Render deterministic <compacted-summary> checkpoint for current query
 *   - checkpoint_record_fact      : Record or update an epistemic entry (成立/边缘/阴性/未验证)
 */

import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import { normalizeProject, normalizeStatus, normKey } from '../core/codec.js';
import { consolidateTurn, readConsolidatedIndex } from '../core/consolidator.js';
import { buildIIPSIndex, saveIIPSIndex, searchIIPS } from '../core/iips.js';
import { buildCheckpoint } from '../core/renderer.js';

const SERVER_INFO = {
  name: 'compaction-checkpoint-mcp',
  version: '0.5.0',
};

const TOOLS = [
  {
    name: 'checkpoint_consolidate_turn',
    description: 'Consolidate a conversation turn: archive raw messages to L3 JSONL, extract keywords, rebuild the L0/L1/L2 IIPS directory & inverted index, and render a fresh checkpoint.',
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: false,
      openWorldHint: false,
    },
    inputSchema: {
      type: 'object',
      properties: {
        workspaceRoot: { type: 'string', description: 'Workspace directory path (defaults to cwd).' },
        sessionId: { type: 'string', description: 'Session identifier.' },
        line: { type: 'string', description: 'Research/workstream line key.' },
        userMessage: { type: 'string', description: 'User message in this turn.' },
        assistantMessage: { type: 'string', description: 'Assistant response in this turn.' },
        facts: {
          type: 'array',
          description: 'Optional newly verified/borderline/negative/unverified facts to persist.',
          items: {
            type: 'object',
            properties: {
              line: { type: 'string' },
              status: { type: 'string', enum: ['成立', '边缘', '阴性', '未验证'] },
              claim: { type: 'string' },
              evidence: { type: 'string' },
            },
            required: ['claim', 'status'],
          },
        },
      },
      required: ['userMessage'],
    },
  },
  {
    name: 'checkpoint_search',
    description: 'Search historical facts and consolidated turns using the IIPS hierarchical directory and inverted keyword index.',
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
    inputSchema: {
      type: 'object',
      properties: {
        workspaceRoot: { type: 'string', description: 'Workspace directory path (defaults to cwd).' },
        query: { type: 'string', description: 'Search query (Chinese or English).' },
        line: { type: 'string', description: 'Optional workstream line filter.' },
        limit: { type: 'integer', description: 'Max results to return (default 5).' },
      },
      required: ['query'],
    },
  },
  {
    name: 'checkpoint_render',
    description: 'Render a deterministic <compacted-summary> checkpoint from local library.json, IIPS index, and handoff notes.',
    annotations: {
      readOnlyHint: true,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
    inputSchema: {
      type: 'object',
      properties: {
        workspaceRoot: { type: 'string', description: 'Workspace directory path (defaults to cwd).' },
        query: { type: 'string', description: 'Current user prompt/topic for IIPS retrieval.' },
      },
    },
  },
  {
    name: 'checkpoint_record_fact',
    description: 'Add or update an epistemic fact (成立/边缘/阴性/未验证) in library.json and refresh the IIPS index.',
    annotations: {
      readOnlyHint: false,
      destructiveHint: false,
      idempotentHint: true,
      openWorldHint: false,
    },
    inputSchema: {
      type: 'object',
      properties: {
        workspaceRoot: { type: 'string', description: 'Workspace directory path (defaults to cwd).' },
        line: { type: 'string', description: 'Workstream line key.' },
        status: { type: 'string', enum: ['成立', '边缘', '阴性', '未验证'] },
        claim: { type: 'string', description: 'Concise statement of the finding or dead end.' },
        evidence: { type: 'string', description: 'Optional supporting evidence or file reference.' },
      },
      required: ['status', 'claim'],
    },
  },
];

function resolvePaths(workspaceRoot) {
  const root = workspaceRoot ? path.resolve(workspaceRoot) : process.cwd();
  return {
    root,
    libraryPath: path.join(root, 'library.json'),
    notesPath: path.join(root, 'notes', '接续笔记.md'),
    indexPath: path.join(root, '.checkpoints', 'iips-index.json'),
    turnsPath: path.join(root, '.checkpoints', 'turns.json'),
    archiveDir: path.join(root, 'archive', 'checkpoints'),
  };
}

function handleToolCall(name, args = {}) {
  const paths = resolvePaths(args.workspaceRoot);

  if (name === 'checkpoint_consolidate_turn') {
    const res = consolidateTurn({
      sessionId: args.sessionId || 'mcp',
      line: args.line || 'default',
      userMessage: args.userMessage || '',
      assistantMessage: args.assistantMessage || '',
      facts: args.facts || [],
      workspaceRoot: paths.root,
      libraryPath: paths.libraryPath,
      notesPath: paths.notesPath,
      indexPath: paths.indexPath,
      turnsPath: paths.turnsPath,
      archiveDir: paths.archiveDir,
    });
    return { content: [{ type: 'text', text: JSON.stringify(res, null, 2) }] };
  }

  if (name === 'checkpoint_search') {
    const index = readConsolidatedIndex(paths.indexPath);
    const hits = searchIIPS(index, args.query || '', {
      limit: args.limit || 5,
      line: args.line,
    });
    return { content: [{ type: 'text', text: JSON.stringify({ query: args.query, hits }, null, 2) }] };
  }

  if (name === 'checkpoint_render') {
    const text = buildCheckpoint({
      libraryPath: paths.libraryPath,
      notesPath: paths.notesPath,
      indexPath: paths.indexPath,
      query: args.query || '',
    });
    return { content: [{ type: 'text', text: text || '(empty checkpoint — no local state found)' }] };
  }

  if (name === 'checkpoint_record_fact') {
    let raw = { version: 1, lines: {}, entries: [] };
    if (fs.existsSync(paths.libraryPath)) {
      try {
        raw = JSON.parse(fs.readFileSync(paths.libraryPath, 'utf8'));
      } catch {
        raw = { version: 1, lines: {}, entries: [] };
      }
    }
    const project = normalizeProject(raw);
    const line = String(args.line || 'default').trim();
    if (!(line in project.lines)) project.lines[line] = line;
    const status = normalizeStatus(args.status);
    const claim = String(args.claim || '').trim();
    const key = normKey(claim);

    const existing = project.entries.find((e) => e.line === line && normKey(e.claim) === key);
    if (existing) {
      existing.status = status;
      if (args.evidence) existing.evidence = String(args.evidence).trim();
      existing.updatedAt = new Date().toISOString();
    } else {
      project.entries.push({
        id: `f-${Date.now()}-${project.entries.length + 1}`,
        line,
        status,
        claim,
        evidence: args.evidence ? String(args.evidence).trim() : undefined,
        updatedAt: new Date().toISOString(),
      });
    }

    fs.mkdirSync(path.dirname(paths.libraryPath), { recursive: true });
    fs.writeFileSync(paths.libraryPath, JSON.stringify(project, null, 2), 'utf8');

    let turns = [];
    if (fs.existsSync(paths.turnsPath)) {
      try {
        turns = JSON.parse(fs.readFileSync(paths.turnsPath, 'utf8'));
      } catch {
        turns = [];
      }
    }
    const index = buildIIPSIndex({ project, turnNodes: turns });
    saveIIPSIndex(paths.indexPath, index);

    return { content: [{ type: 'text', text: JSON.stringify({ ok: true, line, status, claim, indexStats: index.directory.L0 }, null, 2) }] };
  }

  throw new Error(`Unknown tool: ${name}`);
}

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + '\n');
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', (line) => {
  const trimmed = line.trim();
  if (!trimmed) return;
  let req;
  try {
    req = JSON.parse(trimmed);
  } catch {
    return;
  }

  const { id, method, params } = req;
  if (id === undefined) return; // Notification

  try {
    if (method === 'initialize') {
      send({
        jsonrpc: '2.0',
        id,
        result: {
          protocolVersion: '2024-11-05',
          capabilities: { tools: {} },
          serverInfo: SERVER_INFO,
        },
      });
    } else if (method === 'tools/list') {
      send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
    } else if (method === 'tools/call') {
      const result = handleToolCall(params?.name, params?.arguments);
      send({ jsonrpc: '2.0', id, result });
    } else {
      send({ jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } });
    }
  } catch (err) {
    send({ jsonrpc: '2.0', id, error: { code: -32000, message: err.message } });
  }
});
