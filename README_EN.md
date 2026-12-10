# Compaction Checkpoint (v0.5) — IIPS Deterministic Checkpoints & Mind-Map MCP App for Any AI

English | [中文](README.md)

> **A zero-dependency external checkpoint, epistemic ledger, and interactive mind-map layer complementary to every mainstream LLM.**
> Instead of asking an LLM to recursively summarize its own bloated context (slow, lossy, prone to repeating dead ends), this system maintains a local Single Source of Truth (`library.json` + handoff notes) indexed by an **IIPS 4-tier directory (`L0 → L3`) + inverted keyword index**, rendering deterministic checkpoints in **<1 ms with 0 extra LLM calls**.

---

## Real-World Measurements (23-Turn / 96-Step Live Session)

| Metric | Raw Context / LLM Compaction | **Compaction Checkpoint (IIPS)** |
| :--- | :--- | :--- |
| **Active Context vs. Checkpoint** | `204.8K tokens` | **`~323 tokens` (99.8% smaller)** |
| **Render Latency** | 5,000–19,000 ms (LLM call) | **`0.03 ms` (deterministic local render)** |
| **Extra LLM Cost** | Tokens + quota | **`0` LLM calls ($0 overhead)** |
| **Dead-End Prevention** | Negative results lost in summary | **Explicit `negative` (`阴性`) status boost** |
| **Visualization & Telemetry** | Text only | **Interactive SVG Mind-Map + local token / turn / cache-hit telemetry** |

---

## Multi-AI Compatibility Matrix

| AI Client / Harness | Integration | Adapter |
| :--- | :--- | :--- |
| **Google Antigravity** | Native Plugin + Side-Pane / Full-Page **Mind-Map MCP App** + live local transcript telemetry | [adapters/antigravity-plugin/](adapters/antigravity-plugin/README.md) |
| **Claude Code** | Zero-dep MCP Server (Python 3 or Node.js) + `CLAUDE.md` | [adapters/claude-code/](adapters/claude-code/README.md) |
| **Cursor** | `.cursor/rules/compaction-checkpoint.mdc` + `.cursor/mcp.json` | [adapters/cursor/](adapters/cursor/README.md) |
| **OpenAI Codex / Windsurf / Generic** | `AGENTS.md` + MCP Server / CLI | [adapters/codex-universal/](adapters/codex-universal/README.md) |
| **DeepSeek Harness (DSH)** | Original reference plugin ([`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint)) | [adapters/dsh/](adapters/dsh/README.md) |
| **Browser Demo (Zero Install)** | Standalone HTML / GitHub Pages Mind-Map | [docs/index.html](docs/index.html) |

---

## Quick Start

### Python 3 Zero-Dependency MCP App Server (Recommended)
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

### Node.js Core, Tests & CLI
```bash
npm test
npm run demo
node src/cli.js render --query "next step"
```
