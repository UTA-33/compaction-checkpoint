# Changelog

## v0.5.0 (2026-12-10)
- **IIPS Engine (`src/core/iips.js`)**: Added zero-dependency CN/EN keyword extraction, `L0/L1/L2/L3` hierarchical directory construction, inverted index persistence, and IDF + epistemic-status-weighted retrieval (`searchIIPS`).
- **Per-Turn Consolidation (`src/core/consolidator.js`)**: Added `consolidateTurn()` to archive raw turns to L3 JSONL, extract keywords, update `library.json`, rebuild the IIPS directory, and render a fresh checkpoint after every turn.
- **Universal MCP Server (`src/mcp/server.js`) & CLI (`src/cli.js`)**: Exposed `checkpoint_consolidate_turn`, `checkpoint_search`, `checkpoint_render`, and `checkpoint_record_fact` over stdio JSON-RPC 2.0 so any AI client can attach it.
- **Unit Tests (`tests/run-tests.mjs`)**: Added `node:test` coverage for custom lines, IIPS retrieval, per-turn consolidation, and size-guard enforcement.
- **Bilingual Showcase Docs**: Updated `README.md` and added `README_EN.md`.

## v0.4.0
- Extracted zero-dependency `codec.js`, `renderer.js`, and `archive.js` from DSH-specific code; removed hardcoded `A–D` line restriction; added Antigravity Skill adapter.
