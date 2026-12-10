# Changelog

## v0.5.1 (2026-12-11) — Credibility Alignment & Storage Hardening
- **P0 — Documentation & Demo Honesty**:
  - Repositioned the project as a **local-first epistemic ledger & deterministic checkpoint renderer** for MCP-compatible clients and CLI-capable agents.
  - Separated **Measured / Estimated / Demo / Pending** claims in `README.md` and `README_ZH.md`; replaced semantic-compression wording with explicit `size ratio` + `estimated tokens` labels and clear platform verification status (`Verified` vs. `Integration Guide`).
  - Removed hardcoded `Math.max(0.03, ...)` latency floor in `docs/index.html` and prominently labeled offline browser mode as `Offline Demo Mode (Example Fixture)`.
- **P1 — Canonical Python Backend & Data Safety (`src/mcp_app/server.py`)**:
  - Separated `recordType` (`fact` / `turn_observation` / `tool_result`) from `verificationStatus` (`verified` / `partial` / `rejected` / `unverified`), added `provenance`, `scope`, and status change `history`.
  - Fixed `turn_observation` default status in both Python and Node (`consolidator.js`) so ordinary turns default to `unverified` and are never auto-promoted to `verified`.
  - Added fail-closed `CorruptedStoreError` (refuses to silently overwrite broken JSON), atomic file writes (`os.replace`), `KB_DIR` path boundary enforcement, secret redaction in L3 JSONL archives, session-scoped turn search, and `iips_consolidate_turn` parity in the Python canonical backend.
  - Added fault-injection unit tests in `tests/test_server.py`.
- **P2 — Reproducible Local Benchmark (`bench/run.py`)**:
  - Added `bench/run.py` reporting environment, dataset scale, median/p95/p99 latency (in-process vs. disk-read), and explicitly labeled estimated tokens.

## v0.5.0 (2026-12-10)
- Added IIPS 4-tier directory, inverted keyword index, Antigravity Mind-Map MCP App, live local transcript telemetry, per-conversation 3-mode switch (`off` / `template` / `both`), and multi-AI adapter guides.
