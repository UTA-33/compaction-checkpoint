# Antigravity Plugin Adapter（含侧边栏脑图 + 实时上下文遥测）

本目录提供与 **Google Antigravity** 原生集成的完整插件配置，支持：
- **左侧导航栏（Global）** 与 **右侧辅助面板 `+` 菜单（Side Pane）** 可选打开交互式 **IIPS 脑图与个人知识库**；
- **滚轮缩放、拖拽平移、点击主线展开/收起**、窄屏自适应标签；
- **纯本地 0 模型花销的实时会话指标**：直接读取本地 `transcript.jsonl`，展示当前上下文 Token、对话轮次/步数、真实 Prompt Cache 缓存命中率、以及 IIPS 检查点压缩比。

## 安装方式
1. 将插件清单（`plugin.json`、`rules/AGENTS.md`、`skills/compaction-checkpoint/SKILL.md`、`assets/logo.svg`、`mcp_config.json`）放到：
   - Windows: `%USERPROFILE%\.gemini\config\plugins\compaction-checkpoint\`
   - macOS / Linux: `~/.gemini/config/plugins/compaction-checkpoint/`
2. 在 `mcp_config.json` 中将 `server.py` 与 `CHECKPOINT_KB_DIR` 改为你的本地路径（需 Python 3，零第三方依赖）。
3. 在 Antigravity 的 **设置（Settings）> MCP Servers** 中刷新，即可在侧边栏 `+` 菜单打开 **「IIPS 脑图与知识库」**。
