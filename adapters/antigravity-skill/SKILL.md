---
name: compaction-checkpoint
description: Maintain deterministic externalized state checkpoints (JSON research/project ledger + Markdown handoff notes) to prevent context degradation in long research or engineering sessions. Use whenever starting a new session, finishing an experiment/milestone, before compacting context, or when the user asks to save/resume a checkpoint.
---

# Compaction Checkpoint (Externalized State Protocol)

Never rely solely on lossy LLM conversation summaries to preserve hard facts across long sessions. Maintain two lightweight local files as the **Single Source of Truth**:

1. `library.json` (or `project.json`): Structured epistemic ledger with explicit status layering:
   - `成立` (verified): Confirmed findings, working baselines, verified facts.
   - `边缘` (borderline): Partial or inconclusive results needing follow-up.
   - `阴性` (negative): Disproved hypotheses or dead ends (**do not repeat**).
   - `未验证` (unverified): Open hypotheses or queued experiments.
2. `notes/接续笔记.md` (or `notes/handoff.md`): Concise Markdown handoff with:
   - `## 1. 当前目标` (Current Goal)
   - `## 2. 已确认进展` (Verified Progress)
   - `## 3. 踩坑与否决` (Dead Ends / Do Not Repeat)
   - `## 4. 下一步` (Next Concrete Action)

## Workflow

### On Session Start / Resume
1. Read `notes/接续笔记.md` (focusing on `## 1. 当前目标` and `## 4. 下一步`) and `library.json` before proposing new work.
2. Summarize the active goal, next step, and any `阴性` / `边缘` constraints in 3–5 bullet points so the user confirms alignment.

### After an Experiment, Analysis, or Milestone
1. Update `library.json` entries with the observed status (`成立` / `边缘` / `阴性` / `未验证`) and concise evidence.
2. Update `notes/接续笔记.md` (`## 1. 当前目标` and `## 4. 下一步`) so a fresh session—or a deterministic checkpoint renderer—can resume immediately with zero model summarization drift.

### Before Context Compaction or `/compact`
1. Ensure both files are up to date before compacting or starting a fresh conversation.
2. Never overwrite or delete unarchived raw logs; treat the local ledger and handoff notes as the authoritative state.
