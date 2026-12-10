# OpenAI Codex / Universal `AGENTS.md` Adapter

适用于 **OpenAI Codex CLI**、**Windsurf**、**OpenCode** 以及任何支持 `AGENTS.md` + MCP / CLI 的 AI Agent。

## 1. 将以下协议加入项目根目录 `AGENTS.md`

```markdown
## Compaction Checkpoint (IIPS) Protocol
- Treat `library.json` (epistemic ledger) and `notes/接续笔记.md` (handoff notes) as the Single Source of Truth.
- Never repeat any entry marked `阴性` (negative / disproved).
- After each milestone or before context compaction, update both files and run:
  `python /path/to/compaction-checkpoint/src/mcp_app/server.py` (via MCP) or
  `node /path/to/compaction-checkpoint/src/cli.js consolidate ...` (via CLI).
```

## 2. 通过 CLI 直接互补任意大模型（甚至无需 MCP）
即使目标 AI 不支持 MCP，只要能跑终端命令，就可以直接调用：
```bash
node src/cli.js render --query "当前问题"
node src/cli.js search "关键词"
```
