# Claude Code Adapter — Compaction Checkpoint (IIPS)

将 IIPS 外置确定性检查点接入 **Claude Code**，只需两步：

## 1. 挂载 MCP Server（零依赖，支持 Python 3 或 Node.js）

在项目根目录的 `.mcp.json`（或 `~/.claude.json`）中加入：

```json
{
  "mcpServers": {
    "compaction-checkpoint": {
      "command": "python",
      "args": ["/path/to/compaction-checkpoint/src/mcp_app/server.py"],
      "env": {
        "CHECKPOINT_KB_DIR": "/path/to/your/knowledge-base"
      }
    }
  }
}
```
> 若更偏好 Node.js 版无 UI 纯工具服务，可将 `args` 改为 `["/path/to/compaction-checkpoint/src/mcp/server.js"]`。

## 2. 将下方规则添加到项目根目录的 `CLAUDE.md`

```markdown
# Compaction Checkpoint (IIPS) Protocol
- Session start: read `library.json` and `notes/接续笔记.md` (or call `iips_render_checkpoint`) before proposing work.
- Epistemic layering: tag every verified finding (`成立`), borderline (`边缘`), disproved dead end (`阴性` — NEVER repeat), or todo (`未验证`).
- Before `/compact`: update `library.json` and `notes/接续笔记.md`, and run `iips_render_checkpoint` so hard facts never drift.
```
