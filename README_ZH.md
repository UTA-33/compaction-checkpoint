# Compaction Checkpoint (v0.5) — 基于 IIPS 分级索引的跨平台 AI 检查点与脑图插件

[English](README.md) | 简体中文 | [在线脑图演示](https://uta-33.github.io/compaction-checkpoint/)

> **与所有主流 LLM 互补的外置“每轮巩固 + 分级脑图 + 关键词检索”检查点系统：**
> 放弃让大模型在长对话后“递归自我总结”，改为**外置结构化台账（`library.json`）+ 接续笔记（`接续笔记.md`）+ IIPS 四级目录与倒排索引**，以 **0 模型调用、毫秒级确定性渲染** 保持硬事实与阴性防踩坑记忆，并自带**侧边栏交互式脑图与 0 花销实时遥测**。

---

## 实测效果（来自真实 23 轮 / 96 步连续开发会话）

| 指标 | 传统长上下文 / LLM 摘要 | **Compaction Checkpoint (IIPS)** |
| :--- | :--- | :--- |
| **当前上下文 vs 检查点体积** | `204.8K tokens`（原生上下文） | **`~323 tokens`（体积节省 99.8%）** |
| **生成耗时** | 5,000–19,000 ms（调模型总结） | **`0.03 ms`（纯本地确定性渲染）** |
| **额外模型花销** | 消耗 Token 与配额 | **`0` 模型调用（$0 额外成本）** |
| **防重复踩坑能力** | 摘要易丢失已否决细节 | **显式 `阴性` 状态高权重召回** |
| **可视化与监控** | 纯文本 | **交互式 SVG 脑图（滚轮缩放/拖拽/主线折叠）+ 本地真实 Token/轮次/缓存命中率** |

---

## 多 AI 平台适配矩阵（一套核心，全平台通用）

| 平台 / 客户端 | 接入方式 | 适配文件 |
| :--- | :--- | :--- |
| **Google Antigravity** | 原生插件 + 侧边栏/全屏 **交互式脑图 MCP App** + 实时日志遥测 | [adapters/antigravity-plugin/](adapters/antigravity-plugin/README.md) |
| **Claude Code** | 标准 MCP Server（Python 3 / Node.js）+ `CLAUDE.md` 规则 | [adapters/claude-code/](adapters/claude-code/README.md) |
| **Cursor** | `.cursor/rules/compaction-checkpoint.mdc` + `.cursor/mcp.json` | [adapters/cursor/](adapters/cursor/README.md) |
| **OpenAI Codex / Windsurf / 通用 Agent** | `AGENTS.md` 协议 + MCP Server / CLI | [adapters/codex-universal/](adapters/codex-universal/README.md) |
| **DeepSeek Harness (DSH)** | 原始参考实现插件（[`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint)） | [adapters/dsh/](adapters/dsh/README.md) |
| **免安装浏览器体验** | 单文件离线 / GitHub Pages 脑图工作台 | [在线演示](https://uta-33.github.io/compaction-checkpoint/) |

---

## 快速开始

### 1. Python 3 零依赖 MCP App（推荐，含脑图 UI + 实时遥测）
```json
{
  "mcpServers": {
    "iips-mindmap": {
      "command": "python",
      "args": ["/path/to/compaction-checkpoint/src/mcp_app/server.py"],
      "env": {
        "CHECKPOINT_KB_DIR": "/path/to/knowledge-base"
      }
    }
  }
}
```
运行单元测试：
```bash
python -m unittest discover -s tests -p "test_*.py" -v
```

### 2. Node.js 零依赖核心与 CLI
```bash
npm test
npm run demo
node src/cli.js render --query "下一步"
```

---

## License
MIT
