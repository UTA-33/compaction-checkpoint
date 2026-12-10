# GitHub 发布与冷启动推广清单

## 1. GitHub 仓库门面优化（发布 v0.5.0 前）
- **仓库 About 简介（英文，方便国际搜索）**：
  `Deterministic IIPS checkpoints, epistemic ledger & interactive mind-map MCP App for Antigravity, Claude Code, Cursor, Codex & DSH — prevent LLM context rot in <1ms with 0 extra LLM cost.`
- **推荐 Topics 标签**（在仓库主页右侧 About 齿轮里填上）：
  `llm-agents` `context-engineering` `mcp-server` `mcp-app` `compaction` `checkpoint` `antigravity` `claude-code` `cursor` `mindmap`
- **开启 GitHub Pages（让路人免安装直接玩脑图）**：
  1. 推送代码到 `main` 分支后，进入仓库 **Settings > Pages**；
  2. Source 选择 **Deploy from a branch** → 分支选 `main`、目录选 `/docs` → Save；
  3. 几分钟后会生成 `https://uta-33.github.io/<repo-name>/`，把这个链接填进仓库 About 的 Website 栏！
- **发布正式 Release**：
  在仓库右侧 **Releases > Draft a new release**，Tag 填 `v0.5.0`，直接粘贴 `CHANGELOG.md` 内容并附上一张侧边栏脑图截图。

## 2. 第一波冷启动渠道（按投入产出比排序）
1. **MCP 生态导航站提交（最精准的 AI 重度用户）**：
   - 提交 PR 到 GitHub 上的 `awesome-mcp-servers`（如 `punkpeye/awesome-mcp-servers`、`wong2/awesome-mcp-servers`）
   - 在 **Smithery** / **PulseMCP** 提交你的 MCP Server（强调零依赖 + 内置交互式脑图 MCP App）
2. **中文技术社区**（使用 `marketing/POST_ZH.md`）：
   - **Linux.do** / **V2EX（分享创造节点）** / **知乎** / **掘金**
3. **英文开发者社区**（使用 `marketing/POST_EN.md`）：
   - **Reddit**：`r/LocalLLaMA`、`r/ClaudeAI`、`r/AI_Agents`
   - **Hacker News**：发 `Show HN`
   - **X (Twitter)**：发 4 条 Thread 并配 15 秒录屏（展示滚轮缩放脑图 + 点主线展开 + 顶栏 `0.03 ms / 0 花销`）
