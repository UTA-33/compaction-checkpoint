# Cursor Adapter — Compaction Checkpoint (IIPS)

## 1. 安装规则（Rule）
将 `compaction-checkpoint.mdc` 复制到你的项目目录：
```text
<your-project>/.cursor/rules/compaction-checkpoint.mdc
```

## 2. 挂载 MCP Server
在 `<your-project>/.cursor/mcp.json` 中添加：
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
挂载后，Cursor Agent 可直接调用 `iips_search`、`iips_render_checkpoint` 等工具进行零模型花销的关键词检索与检查点渲染。
