# English Community Launch Posts (X / Reddit / Hacker News)

---

## 1. X (Twitter) Thread

**Tweet 1 (Hook)**
Stop asking LLMs to recursively summarize their own bloated context.

Recursive compaction is lossy, slow (5–19s), and drops the exact edge cases and failed attempts you need most.

I built **Compaction Checkpoint (IIPS)** — a zero-LLM-cost, deterministic external checkpoint & mind-map layer that works with Antigravity, Claude Code, Cursor, Codex & DSH. 🧵👇

**Tweet 2 (How it works)**
Instead of asking a model to "remember what happened", it treats two local files (`library.json` + `notes.md`) as the Single Source of Truth with explicit epistemic status:
- Verified (`成立`)
- Borderline (`边缘`)
- **Negative / Do-Not-Repeat (`阴性`)** ← boosted in retrieval so agents stop repeating dead ends
- Unverified (`未验证`)

**Tweet 3 (IIPS + Real Numbers)**
Every turn archives raw messages to L3 JSONL (fail-closed), extracts CN/EN keywords into an inverted index, and updates an `L0 → L1 → L2 → L3` hierarchical directory.

On a real 23-turn / 96-step session (204.8K context tokens):
- IIPS checkpoint: **~323 tokens** (99.8% smaller)
- Render latency: **0.03 ms**
- Extra LLM cost: **$0**

**Tweet 4 (Visual + Multi-AI CTA)**
It ships with:
- Interactive Mind-Map MCP App (wheel zoom, click-to-expand branches, live context/turn/cache telemetry)
- Zero-dependency Python & Node MCP Server + CLI
- Drop-in adapters for Antigravity, Claude Code, Cursor, Codex & DSH

MIT licensed. Try it / star it here:
`https://github.com/UTA-33/dsh-compaction-checkpoint`

---

## 2. Reddit (`r/LocalLLaMA`, `r/ClaudeAI`, `r/AI_Agents`) & Hacker News (`Show HN`)

**Title:**
`Show HN: Deterministic IIPS checkpoints & mind-map MCP app to prevent LLM context rot (0.03ms, 0 LLM calls)`

**Body:**
When running long multi-turn research or coding sessions with LLM agents, standard compaction ("ask the model to summarize the conversation so far") has two persistent failure modes:
1. **Summarization drift**: exact constraints, numbers, and *negative results* (approaches already tried and disproved) get smoothed away, causing the agent to loop on dead ends.
2. **Latency & token overhead**: calling a model to summarize costs 5–19 seconds and extra tokens.

I originally prototyped an external file-rendered checkpoint for DeepSeek Harness, and just rebuilt it into a **zero-dependency, cross-agent system (v0.5)** complementary to any mainstream LLM:

- **Epistemic Status Layering**: Entries in `library.json` are explicitly tagged `verified` / `borderline` / `negative (do-not-repeat)` / `unverified`.
- **IIPS 4-Tier Directory (`L0 → L3`) + Inverted Index**: Extracts keywords after each turn, archives raw turns to L3 JSONL before any replacement (fail-closed), and retrieves relevant history with IDF + status weighting (boosting `negative` entries).
- **Universal MCP Server & Interactive Mind-Map**: Zero-dependency Python/Node MCP server (`iips_search`, `iips_render_checkpoint`, `open_mindmap`) plus drop-in configs for **Antigravity** (native side-pane interactive mind-map + live local transcript token/cache telemetry), **Claude Code**, **Cursor**, **Codex**, and **DSH**.
- **Measured on a real 23-turn / 96-step session**: 204.8K active context tokens distilled into a ~323-token deterministic checkpoint in **0.03 ms** with **0 extra LLM calls**.

Repo (MIT): `https://github.com/UTA-33/dsh-compaction-checkpoint`
Would love feedback on the epistemic layering model and how others prevent context rot in long agent loops!
