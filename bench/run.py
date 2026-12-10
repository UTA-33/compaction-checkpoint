#!/usr/bin/env python3
"""
Reproducible Local Latency & Size Benchmark for Compaction Checkpoint (IIPS)
Reports environment, dataset scale, measurement boundary (in-process vs disk-read),
median / p95 / p99 latencies, and explicitly labeled estimated tokens (chars / 2.2).
"""

import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "mcp_app"))

import server  # noqa: E402


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(round((p / 100.0) * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def generate_synthetic_project(num_lines: int = 6, entries_per_line: int = 15) -> dict:
    statuses = ["成立", "边缘", "阴性", "未验证"]
    lines = {f"line-{i}": f"主线 {i}：研究方向 {i}" for i in range(1, num_lines + 1)}
    entries = []
    for i in range(1, num_lines + 1):
        for j in range(1, entries_per_line + 1):
            st = statuses[(i + j) % len(statuses)]
            entries.append({
                "id": f"f-{i}-{j}",
                "line": f"line-{i}",
                "recordType": "fact",
                "status": st,
                "provenance": "human_review",
                "claim": f"实验 {i}-{j} 关于 IIPS 倒排索引、关键词检索与长上下文接续边界验证",
                "evidence": f"experiments/line-{i}/run-{j}.log",
                "scope": "仅适用于本地工作区测试集" if st == "阴性" else "",
            })
    return {"version": 2, "lines": lines, "entries": entries}


def run_benchmark(iterations: int = 200) -> dict:
    query = "IIPS 倒排索引 关键词 长上下文 边界"
    with tempfile.TemporaryDirectory() as tmp:
        orig_kb, orig_lib, orig_turns = server.KB_DIR, server.LIBRARY_PATH, server.TURNS_PATH
        try:
            server.KB_DIR = Path(tmp)
            server.LIBRARY_PATH = server.KB_DIR / "library.json"
            server.TURNS_PATH = server.KB_DIR / ".checkpoints" / "turns.json"

            proj = server.save_project(generate_synthetic_project(num_lines=6, entries_per_line=15))

            # Warmup
            server.render_checkpoint(proj, query=query)

            # 1. In-process render + search latency
            inproc_ms = []
            cp_text = ""
            for _ in range(iterations):
                t0 = time.perf_counter()
                cp_text, _ = server.render_checkpoint(proj, query=query)
                inproc_ms.append((time.perf_counter() - t0) * 1000.0)

            # 2. Disk-read + JSON parse + render latency
            disk_ms = []
            for _ in range(iterations):
                t0 = time.perf_counter()
                loaded = server.load_project()
                server.render_checkpoint(loaded, query=query)
                disk_ms.append((time.perf_counter() - t0) * 1000.0)

            inproc_ms.sort()
            disk_ms.sort()
            est_tokens = max(1, round(len(cp_text) / 2.2))

            return {
                "environment": {
                    "os": f"{platform.system()} {platform.release()}",
                    "machine": platform.machine(),
                    "python": platform.python_version(),
                },
                "dataset": {
                    "lines": len(proj["lines"]),
                    "entries": len(proj["entries"]),
                    "queryChars": len(query),
                    "iterations": iterations,
                    "note": "Warm OS file cache; excludes MCP stdio transport & Python process cold start.",
                },
                "inProcessRenderMs": {
                    "median": round(statistics.median(inproc_ms), 3),
                    "p95": round(percentile(inproc_ms, 95), 3),
                    "p99": round(percentile(inproc_ms, 99), 3),
                },
                "diskLoadAndRenderMs": {
                    "median": round(statistics.median(disk_ms), 3),
                    "p95": round(percentile(disk_ms, 95), 3),
                    "p99": round(percentile(disk_ms, 99), 3),
                },
                "outputSize": {
                    "checkpointChars": len(cp_text),
                    "estimatedTokensCharsDiv2_2": est_tokens,
                    "renderLlmCalls": 0,
                },
            }
        finally:
            server.KB_DIR, server.LIBRARY_PATH, server.TURNS_PATH = orig_kb, orig_lib, orig_turns


if __name__ == "__main__":
    print(json.dumps(run_benchmark(iterations=200), ensure_ascii=False, indent=2))
