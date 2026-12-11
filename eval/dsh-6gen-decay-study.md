# Empirical Case Study: 6-Generation Recursive LLM Compaction vs. Deterministic IIPS Checkpoints

> **Dataset**: Anonymized metrics extracted from real multi-day research sessions recorded in DeepSeek Harness (DSH v4 JSONL logs, stratified by compaction depth: 1, 4, and 6 compactions).
> **Open Call**: These measurements come from **DeepSeek Harness (DSH)** logs. We do not yet know whether native compaction in **Antigravity, Claude Code, Cursor, or Codex** exhibits the same cross-generation decay curve — **community traces and cross-harness measurements are very welcome!**

---

## 1. Stratified Real-Session Compaction Overview (DSH Native LLM Compaction)

| Depth Tier | Session ID (prefix) | Raw Log Size | Compaction Count | Total Official Wait Time | Mean Latency / Compaction |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Low (Min)** | `session-dc4a7d54` | 18.05 MB | **1** | `19.00 s` | `19.00 s` |
| **Medium (Median)** | `session-ff189fee` | 45.80 MB | **4** | `88.47 s` | `22.12 s` |
| **High (Max)** | `session-84ac0d2b` | 59.18 MB | **6** | **`134.76 s`** | **`22.46 s`** |

---

## 2. Generation-by-Generation Decay Curve (`session-84ac0d2b`, 6 Generations)

Measured directly from the 6 `compaction/summary` events recorded in `session-84ac0d2b`:

| Generation | Official LLM Latency | Summary Text (chars) | Est. Tokens (`chars / 2.2`) | Unique File Refs | Negative / Failure Mentions | **Gen #1 File Ref Survival** |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Gen #1** | `17.06 s` | `10,118` | `~4,599` | `20` | `10` | **20 / 20 (100.0%)** |
| **Gen #2** | `30.64 s` | `16,783` | `~7,629` | `38` | `12` | **1 / 20 (5.0%)** |
| **Gen #3** | `22.58 s` | `7,061` | `~3,210` | `10` | `8` | **0 / 20 (0.0%)** |
| **Gen #4** | `18.19 s` | `9,110` | `~4,141` | `8` | `10` | **0 / 20 (0.0%)** |
| **Gen #5** | `18.68 s` | `9,912` | `~4,505` | `9` | `8` | **1 / 20 (5.0%)** |
| **Gen #6** | `27.61 s` | `7,764` | `~3,529` | `17` | **3** | **0 / 20 (0.0%)** |

### Key Observations
1. **Latency & Token Overhead**: Every official compaction paused the workflow for **17–31 seconds** (2 minutes 15 seconds cumulative across 6 compactions), while each generated summary still consumed **3,210–7,629 estimated tokens**.
2. **Summary Truncation Cliff**: Between Gen #2 (`16,783 chars`) and Gen #3 (`7,061 chars`), the summary size was cut by more than half.
3. **Cross-Generation Drop-Off**: Of the 20 unique script/file references present in Gen #1, only **1/20 (5%)** survived into Gen #2 and **0/20 (0%)** into Gen #3–#4 and Gen #6. Negative/failure mentions dropped from **12** (Gen #2) to **3** (Gen #6).
   - *Fair note*: Part of the Gen #1 drop-off naturally reflects shifting subtasks over a long research arc — which is precisely why verified conclusions and disproved dead ends should be persisted in an explicit epistemic ledger rather than left to recursive summarization heuristics.

---

## 3. Side-by-Side Comparison: Official Recursive Compaction vs. Compaction Checkpoint (IIPS)

| Dimension | Official Recursive LLM Compaction (`session-84ac0d2b`, 6 gens) | **Compaction Checkpoint (IIPS) (`bench/run.py`, 6 lines / 90 entries)** |
| :--- | :--- | :--- |
| **Latency per compaction** | `17.06 s – 30.64 s` (mean **`22.46 s`**) | Median **`3.41 ms`** in-process / **`3.98 ms`** disk-load+render (p99 `6.85 ms`) |
| **LLM calls during render** | `1` full LLM call per compaction | **`0` LLM calls** |
| **Output size (est. tokens)** | `~3,210 – 7,629 est. tokens` | **`~639 est. tokens`** (`1,406 chars`) |
| **Curated `verified` / `rejected` retention across N gens** | Decays under recursive truncation (Gen #1 file refs `0%` by Gen #3; negative mentions `12 → 3`) | **`100%` deterministic retention** across unlimited compactions (explicit `阴性/rejected` boost) |
| **Raw history safety** | Replaced in active context | Fail-closed **L3 JSONL archive** with secret redaction + atomic writes |
| **Recommended usage** | Standalone default for unstructured chat | Standalone (`template`) for fast zero-LLM resets, or **Hybrid (`both`)** for hard-fact + dead-end insurance alongside native summaries |

---

## 4. Call for Cross-Harness Benchmarks

These numbers only reflect **DeepSeek Harness (DSH)**'s built-in compaction engine. Different harnesses (Antigravity, Claude Code, Cursor, Codex, Windsurf) use different compaction prompts and pruning heuristics. If you have multi-compaction session logs from another AI harness, we'd love to compare decay curves and add them to this benchmark!
