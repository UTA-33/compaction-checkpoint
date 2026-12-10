# Project Rules: Compaction Checkpoint Protocol

This workspace follows the **Externalized Deterministic Checkpoint** pattern to prevent context degradation in long sessions:

1. **Session Start**: Before making changes or proposing next steps, read `notes/接续笔记.md` and `library.json` to align on `## 1. 当前目标`, `## 4. 下一步`, and any `阴性` (disproved / do-not-repeat) entries.
2. **Epistemic Hygiene**: Whenever an experiment, implementation, or verification completes, update `library.json` with its status (`成立` / `边缘` / `阴性` / `未验证`) and update `notes/接续笔记.md`.
3. **Zero-Drift Handoff**: Before running `/compact` or ending a long session, ensure both `library.json` and `notes/接续笔记.md` reflect the latest verified state.
