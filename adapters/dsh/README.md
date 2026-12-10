# DeepSeek Harness (DSH) Adapter Notes

The original [`UTA-33/dsh-compaction-checkpoint`](https://github.com/UTA-33/dsh-compaction-checkpoint) plugin serves as the **first reference implementation** of the Deterministic Externalized Checkpoint pattern.

## How it maps to `src/core/`

- `src/core/codec.js` ← replaces the hardcoded `LINE_ORDER = ['A', 'B', 'C', 'D']` restriction with dynamic line discovery from `library.json`.
- `src/core/renderer.js` ← extracts `buildCheckpoint`, `extractRecentUserMessages`, and the `checkpointFits` (`<= 0.22 * shadowChars`) size guard.
- `src/core/archive.js` ← isolates the fail-closed `archive-before-replace` JSONL writer.

## Recommended Fixes When Integrating Back into DSH `index.js`

1. **Preserve custom config keys on write-back**: When `checkpoint_arm` or `/plugin-checkpoint` writes `~/.dsh/brain/checkpoint_sessions.json`, merge with the existing parsed config (`{ ...existing, modes, enabled, workspaceRoot }`) instead of overwriting and dropping `libraryPath`, `notesPath`, `goalHeading`, and `nextHeading`.
2. **Keep `modes` intact in `checkpoint_arm`**: Update `modes[sid]` alongside `enabled` so `both` mode settings on other sessions are not wiped.
3. **Refresh UI widget on conversation change**: Re-fetch `/plugin-checkpoint` (`op: 'state'`) when the active conversation ID changes, not only on initial component mount.
