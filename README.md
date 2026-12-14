# Compaction Checkpoint (v0.6.1) — Local-First Epistemic Ledger, Deterministic Checkpoint Renderer & Interactive Mind-Map MCP App

[![M8ven Score](https://m8ven.ai/badge/mcp/uta-33-compaction-checkpoint-8yfnek?v=ae4c1d0c22e9185f3d47df4040af9935)](https://m8ven.ai/mcp/uta-33-compaction-checkpoint-8yfnek?s=readme)

English | [简体中文](README_ZH.md) | [Interactive Browser Demo (Example Fixture)](https://uta-33.github.io/compaction-checkpoint/)

> **A local-first epistemic ledger and deterministic checkpoint renderer for MCP-compatible clients and CLI-capable agents.**
> Explicitly store verified findings (`成立`), borderline items (`边缘`), **disproved dead ends (`阴性`)**, and open tasks (`未验证`) in auditable local files (`library.json` + handoff notes), and deterministically render structured checkpoints with **0 LLM calls during rendering** to help mitigate context loss and repeated dead ends across long sessions.

---

## Scope & Honest Boundaries

| Question | Answer |
| :--- | :--- |
| **What it stores** | Plain-text `library.json` (epistemic ledger with `recordType`, `verificationStatus`, `provenance`, `scope`, and change `history`), Markdown handoff notes, session-scoped `turns.json` (default `unverified`), and secret-redacted L3 `.jsonl` raw archives. |
| **What it does NOT do automatically** | It does **not** magically replace reading source files, does **not** automatically verify whether an LLM's claim is true (ordinary turns default to `unverified`), and does **not** intercept host compaction unless the host exposes a compaction hook (as in the DSH prototype). |
| **Cost boundary** | **Checkpoint rendering, keyword indexing, and local telemetry parsing make 0 LLM calls.** Normal conversation turns, tool calls, and asking an agent to edit the ledger still consume tokens normally. |
| **Canonical backend** | **Python 3 (`src/mcp_app/server.py`)** is the canonical, tested backend (atomic writes, fail-closed corrupted JSON protection, L3 archiving, 22% size guard, MCP App UI). The Node.js modules (`src/core/`, `src/mcp/`) are maintained as a **reference / experimental** implementation. |

---

## Trigger & Automation Boundaries

```mermaid
flowchart TB
    U["User / Agent / Host Hook"] -->|"Explicit call or rule trigger"| A["1. Archive raw turn to L3 JSONL (Fail-Closed + Secret Redaction)"]
    A --> B["2. Record session-scoped turn_observation (default: unverified)"]
    B --> C["3. Deterministic IIPS keyword extraction & inverted index search"]
    L["Human / Agent curated library.json (verified / partial / rejected / unverified)"] --> C
    C --> D["4. Deterministic <compacted-summary> render (0 LLM calls)"]
    D --> M["Used standalone (template) or prepended to host summary (both/hybrid)"]
```

- **Automated locally by code**: secret redaction, atomic disk persistence, L3 JSONL archiving, keyword extraction, inverted-index scoring, deterministic rendering, and local transcript telemetry parsing.
- **Driven by user or agent rules**: deciding whether a finding is `verified` vs. `rejected` (`阴性`), adding evidence/scope, and maintaining Markdown handoff notes.
- **Host-specific**: intercepting built-in compaction directly (demonstrated in [`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint)).

---

## Platform Verification Status

| Platform / Client | Status | Notes |
| :--- | :--- | :--- |
| **Google Antigravity** | **Verified (End-to-End)** | Tested on Windows with Python 3.14: global plugin bundle + side-pane & full-page **4-tier Interactive Mind-Map MCP App** (`Knowledge Base → Conversation → Workstream → Entry`, wheel zoom, native right-click context menu, 1-click modular multi-select to merge workstreams into a new chat or attach to context, pre-execution confirmation preview + 1-click rollback) + live local `transcript.jsonl` telemetry + per-conversation mode switch (`off` / `template` / `both`). See [adapters/antigravity-plugin/](adapters/antigravity-plugin/README.md). |
| **DeepSeek Harness (DSH)** | **Verified Prototype** | Original compaction-hook prototype at [`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint). See [adapters/dsh/](adapters/dsh/README.md). |
| **Claude Code** | **Integration Guide (Unverified E2E)** | Standard stdio MCP config + `CLAUDE.md` snippet in [adapters/claude-code/](adapters/claude-code/README.md). |
| **Cursor** | **Integration Guide (Unverified E2E)** | `.cursor/rules/compaction-checkpoint.mdc` + `.cursor/mcp.json` in [adapters/cursor/](adapters/cursor/README.md). |
| **Codex / Windsurf / Generic CLI** | **Integration Guide (Unverified E2E)** | `AGENTS.md` + CLI/MCP usage in [adapters/codex-universal/](adapters/codex-universal/README.md). |
| **Browser Demo** | **Example Fixture (Offline)** | [Live Demo](https://uta-33.github.io/compaction-checkpoint/) runs offline with sample data clearly labeled as Demo Fixture. |

---

## Evidence: Measured vs. Estimated vs. Pending

- **Measured (Unit & Fault-Injection Tests — 12/12 Passing)**: `python -m unittest discover -s tests -p "test_*.py" -v` covers CN/EN keyword extraction, `recordType` / `verificationStatus` separation (ordinary turns never auto-promoted to `verified`), corrupted JSON fail-closed refusal (prevents silent overwrite), path boundary enforcement, secret redaction in L3 archives, session isolation, per-conversation mode switching, modular multi-workstream bundle building, immutable rollback snapshots, and C1 conversation layer management.
- **Measured (Reproducible Local Render Latency)**: Run `python bench/run.py` to reproduce median / p95 / p99 local render latency (in-process vs. disk-read) and character/estimated-token sizes on your machine.
- **Measured (6-Generation Real-Session Decay Study)**: Extracted from stratified real DeepSeek Harness logs (1, 4, and 6 compactions; full report in [eval/dsh-6gen-decay-study.md](eval/dsh-6gen-decay-study.md)). Across 6 native LLM compactions (`session-84ac0d2b`, 59.18 MB raw), official summarization took **`17.06 s – 30.64 s`** each (`134.76 s` total) and `~3,210–7,629` est. tokens per summary, while Gen #1 file references dropped to **`1/20 (5%)`** by Gen #2 and **`0/20 (0%)`** by Gen #3, and negative/failure mentions fell from `12` to `3`. By contrast, `bench/run.py` renders a 90-entry IIPS ledger in **`3.41 ms` median (`0` LLM calls)** with **100% deterministic retention** of curated `verified` and `rejected` entries. *(Community traces from Antigravity, Claude Code, Cursor, and Codex are welcome!)*
- **Pending Verification (Planned v0.7)**: Multi-task 4-arm continuation benchmark (Raw Context vs. LLM Summary vs. IIPS Checkpoint vs. Hybrid `IIPS + LLM Summary`) measuring task completion, constraint retention, and dead-end repetition rate.

---

## Quick Start (Canonical Python 3 Backend)

```bash
# 1. Run unit & fault-injection tests (zero external dependencies)
python -m unittest discover -s tests -p "test_*.py" -v

# 2. Run reproducible local benchmark (median / p95 / p99)
python bench/run.py
```

Mount in any MCP-compatible client:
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

---

## License
MIT
