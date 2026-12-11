# Changelog

## v0.6.0 (2026-12-12) — Modular Mind-Map ↔ Conversation Orchestration, Confirmation & Rollback
- **Modular Workstream Orchestration (`src/mcp_app/server.py`, `app.html`)**:
  - Multi-select L1 workstreams via checkboxes (in both Mind-Map SVG nodes and Progress sidebar) or **drag-and-drop L1 card A onto card B** to merge workstreams.
  - Bottom Modular Action Bar supporting **Start New Chat / Merge → New Chat** (`ui/message` `target: "new"` + `ConversationService` fallback), **Attach to Current Chat** (`ui/update-model-context` pill), and **Extract & Copy** for any other conversation/client.
- **Pre-Execution Confirmation & Post-Execution Rollback (Undo)**:
  - Added a confirmation preview modal before merging/launching or attaching context, displaying selected lines, status counts, estimated tokens, and the exact `<compacted-summary>` block.
  - Added automatic immutable snapshots (`KB_DIR/.checkpoints/snapshots/`) before every ledger write, with 1-click **Undo / Rollback** (`app_rollback_snapshot`) and 1-click **Revoke Attached Pill** (`ui/update-model-context` empty clear).
- **Evidence Navigator**:
  - Node editor now displays the full **Status Change Timeline (`history`)**, `provenance`, and `scope`, plus a dedicated panel for **Rollback Snapshots** and **secret-redacted L3 JSONL archive previews**.
- **6-Generation Empirical Compaction Study (`eval/dsh-6gen-decay-study.md`)**:
  - Added anonymized multi-generation compaction latency & decay data from real DSH sessions (1 / 4 / 6 compactions) compared side-by-side against IIPS.
- **Tests**: Expanded `tests/test_server.py` to **11 passing unit & fault-injection tests**.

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
