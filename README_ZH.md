# Compaction Checkpoint (v0.6.1) — 本地优先的认识论台账、确定性检查点渲染器与交互式脑图 MCP App

[English](README.md) | 简体中文 | [在线脑图演示（示例数据）](https://uta-33.github.io/compaction-checkpoint/)

> **面向支持 MCP / CLI 的 AI Agent 的可审计跨会话状态层：**
> 以本地明文台账（`library.json`）与接续笔记显式保存**已验证结论（`成立`）**、**待确认项（`边缘`）**、**已否决路径（`阴性`）**与**待办（`未验证`）**；在检查点渲染阶段以 **0 模型调用** 的确定性方式生成 `<compacted-summary>`，帮助缓解长对话后的目标漂移与重复踩坑。

---

## 定位与诚实边界

| 问题 | 说明 |
| :--- | :--- |
| **保存什么** | 明文 `library.json`（显式区分 `recordType` 记录来源与 `verificationStatus` 验证状态，记录 `scope` 适用条件与变更 `history`）、Markdown 接续笔记、按会话隔离的 `turns.json`（普通轮次默认 `未验证`），以及脱敏后的 L3 `.jsonl` 原始归档。 |
| **不会自动做什么** | **不会**替代模型阅读最新源码；**不会**把普通对话或模型回复自动标成 `成立`；在没有宿主 compaction 钩子的客户端上，**不会**自动拦截宿主的原生压缩（仅 DSH 原型演示了直接拦截）。 |
| **成本边界** | **检查点渲染、关键词建索引与本地日志统计本身为 0 模型调用。** 日常正常对话、工具调用以及让 Agent 帮忙维护台账仍会正常消耗 Token。 |
| **唯一正式后端** | **Python 3（`src/mcp_app/server.py`）** 为唯一正式核心（包含原子写入、损坏 JSON 拒覆盖保护、路径越界检查、密钥脱敏 L3 归档、22% 熔断与脑图 MCP App）。Node.js 目录（`src/core/`、`src/mcp/`）目前定位为**参考/实验实现**。 |

---

## 平台验收状态（如实区分「已实机验证」与「接入文档」）

| 平台 / 客户端 | 当前状态 | 说明 |
| :--- | :--- | :--- |
| **Google Antigravity** | **已实机验证** | 在 Windows + Python 3.14 实测跑通：全局插件 + 右侧栏/全屏 **4 层交互式脑图 MCP App**（`知识库 → 对话 → 主线 → 条目`，滚轮缩放、原生右键菜单、一键 `+ 选中` 合并主线新开对话或挂载当前上下文、执行前确认预览与一键回滚快照）+ 本地 `transcript.jsonl` 遥测 + 按对话独立三档开关（`官方` / `仅检查点` / `混合`）。见 [adapters/antigravity-plugin/](adapters/antigravity-plugin/README.md)。 |
| **DeepSeek Harness (DSH)** | **已验证原型** | 原始 compaction 拦截原型：[`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint)。见 [adapters/dsh/](adapters/dsh/README.md)。 |
| **Claude Code** | **接入文档（待端到端实机验收）** | 标准 stdio MCP 配置与 `CLAUDE.md` 协议：[adapters/claude-code/](adapters/claude-code/README.md)。 |
| **Cursor** | **接入文档（待端到端实机验收）** | `.cursor/rules/compaction-checkpoint.mdc` 与 `.cursor/mcp.json`：[adapters/cursor/](adapters/cursor/README.md)。 |
| **Codex / Windsurf / 通用 CLI** | **接入文档（待端到端实机验收）** | `AGENTS.md` 与命令行说明：[adapters/codex-universal/](adapters/codex-universal/README.md)。 |
| **浏览器在线 Demo** | **离线示例数据（Demo Fixture）** | [在线演示](https://uta-33.github.io/compaction-checkpoint/) 离线运行时会明确标注为示例数据，非实时会话遥测。 |

---

## 证据边界：实测 / 估算 / 待验证

* **已实测（单元测试 + 故障注入测试，12/12 通过）**：运行 `python -m unittest discover -s tests -p "test_*.py" -v` 验证：普通轮次不自动标 `成立`、损坏 JSON 显式报错拒绝覆盖、路径越界拦截、L3 归档常见密钥脱敏、跨会话隔离、单对话三档开关、多主线模块化合并包构建、不可变回滚快照与 C1 对话层管理。
* **已实测（可复现本地渲染性能脚本）**：运行 `python bench/run.py` 输出本机环境、数据规模、median / p95 / p99 耗时以及标注为 `estimated tokens (chars / 2.2)` 的体积数据。
* **已实测（6 代真实长会话衰减实证）**：基于 DeepSeek Harness 真实分层日志（1 / 4 / 6 次压缩，详见 [eval/dsh-6gen-decay-study.md](eval/dsh-6gen-decay-study.md)）。在 6 代连续压缩会话（`session-84ac0d2b`，59.18 MB 原文）中，官方 LLM 摘要单次耗时 **`17.06 s – 30.64 s`**（累计 `134.76 s`）、正文占 `~3,210–7,629` 估算 Token，第 1 代的 20 个关键文件引用到第 2 代仅剩 **`1/20 (5%)`**、第 3 代归零，负向/失败提及从 `12` 次降至 `3` 次；而本地 IIPS 检查点（`bench/run.py`，90 条台账）中位数耗时 **`3.41 ms`**、渲染阶段 **`0` 模型调用**，且台账内 `成立`/`阴性` 条目跨代 **100% 确定性留存**。*(目前仅测了 DSH 日志，欢迎社区补充 Antigravity / Claude Code / Cursor / Codex 的实测对比！)*
* **待验证（计划 v0.7）**：20–30 任务的四组对照接续实验（原始长上下文 vs 普通 LLM 摘要 vs IIPS 检查点 vs IIPS + LLM 混合），客观检验任务完成率与已否决路线重复率。

---

## 快速开始（Python 3 正式后端）

```bash
# 运行单元与故障注入测试（零第三方依赖）
python -m unittest discover -s tests -p "test_*.py" -v

# 运行可复现本地性能基准（输出 median / p95 / p99）
python bench/run.py
```

---

## License
MIT
