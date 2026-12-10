#!/usr/bin/env python3
"""
Zero-Dependency Python MCP App Server for Compaction Checkpoint (IIPS)
Serves:
  - Sidebar (`global`) & Side-Pane (`aux_pane`) interactive Mind-Map + Personal KB UI
  - IIPS keyword search, deterministic checkpoint rendering, and 0-cost local efficiency stats
  - Eager disk persistence to D:\\Documents\\AI-Workspace\\knowledge-base\\library.json
"""

import json
import math
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# Force UTF-8 stdio on Windows
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

APP_URI = "ui://compaction-checkpoint/mindmap.html"
BASE_DIR = Path(__file__).resolve().parent
HTML_PATH = Path(os.environ.get("CHECKPOINT_APP_HTML", str(BASE_DIR / "app.html")))
KB_DIR = Path(os.environ.get("CHECKPOINT_KB_DIR", r"D:\Documents\AI-Workspace\knowledge-base"))
BRAIN_DIR = Path(os.environ.get("ANTIGRAVITY_BRAIN_DIR", str(Path.home() / ".gemini" / "antigravity" / "brain")))
LIBRARY_PATH = KB_DIR / "library.json"
NOTES_PATH = KB_DIR / "notes" / "接续笔记.md"
MODES_PATH = KB_DIR / "session_modes.json"
VALID_MODES = ("off", "template", "both")

STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "your", "have",
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "都", "一个", "这个", "那个", "我们",
}
STATUS_MAP = {
    "成立": "成立", "verified": "成立", "confirmed": "成立", "pass": "成立",
    "边缘": "边缘", "borderline": "边缘", "partial": "边缘",
    "阴性": "阴性", "negative": "阴性", "rejected": "阴性", "failed": "阴性",
    "未验证": "未验证", "unverified": "未验证", "pending": "未验证", "open": "未验证",
}
STATUS_BOOST = {"阴性": 1.35, "成立": 1.2, "边缘": 1.15, "未验证": 1.0}


def norm_status(raw: str) -> str:
    if not raw:
        return "未验证"
    s = str(raw).strip()
    return STATUS_MAP.get(s.lower(), STATUS_MAP.get(s, "未验证"))


def default_project() -> dict:
    return {
        "version": 1,
        "lines": {
            "core": "主线 core：通用 IIPS 检查点引擎",
            "dsh": "主线 dsh：DeepSeek Harness 参考实现",
            "antigravity": "主线 antigravity：Antigravity 侧边栏插件与脑图",
            "showcase": "主线 showcase：对外展示与传播",
        },
        "entries": [
            {
                "id": "core-iips",
                "line": "core",
                "status": "成立",
                "claim": "完成 L0-L3 分级目录、关键词倒排索引与每轮巩固引擎",
                "evidence": "src/core/iips.js & consolidator.js",
            },
            {
                "id": "vector-neg",
                "line": "core",
                "status": "阴性",
                "claim": "纯递归 LLM 摘要或无状态向量召回无法防止重复踩坑",
                "evidence": "需由显式阴性台账强约束",
            },
            {
                "id": "agy-sidebar",
                "line": "antigravity",
                "status": "成立",
                "claim": "通过 Antigravity MCP App 将脑图与知识库嵌入侧边栏与辅助面板",
                "evidence": "src/mcp_app/server.py",
            },
            {
                "id": "line-chat-link",
                "line": "antigravity",
                "status": "未验证",
                "claim": "第二期：主线与对话联动（新开对话 / 原对话继续 / 面板内拖拽投喂）",
                "evidence": "待二期开发",
            },
        ],
    }


def load_project() -> dict:
    if not LIBRARY_PATH.exists():
        KB_DIR.mkdir(parents=True, exist_ok=True)
        proj = default_project()
        LIBRARY_PATH.write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")
        return proj
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return default_project()
        lines = data.get("lines") if isinstance(data.get("lines"), dict) else {}
        entries = data.get("entries") if isinstance(data.get("entries"), list) else []
        cleaned_entries = []
        for idx, e in enumerate(entries):
            if not isinstance(e, dict) or not e.get("claim"):
                continue
            line = str(e.get("line") or "default").strip() or "default"
            if line not in lines:
                lines[line] = line
            cleaned_entries.append({
                "id": str(e.get("id") or f"e-{idx + 1}"),
                "line": line,
                "status": norm_status(e.get("status", "未验证")),
                "claim": str(e.get("claim", "")).strip(),
                "evidence": str(e.get("evidence", "")).strip(),
                "updatedAt": e.get("updatedAt") or "",
            })
        return {"version": int(data.get("version") or 1), "lines": lines, "entries": cleaned_entries}
    except Exception:
        return default_project()


def save_project(proj: dict) -> dict:
    KB_DIR.mkdir(parents=True, exist_ok=True)
    lines = proj.get("lines") if isinstance(proj.get("lines"), dict) else {}
    entries = proj.get("entries") if isinstance(proj.get("entries"), list) else []
    cleaned = []
    now_iso = datetime.now(timezone.utc).isoformat()
    for idx, e in enumerate(entries):
        if not isinstance(e, dict) or not str(e.get("claim", "")).strip():
            continue
        line = str(e.get("line") or "default").strip() or "default"
        if line not in lines:
            lines[line] = line
        cleaned.append({
            "id": str(e.get("id") or f"e-{int(time.time())}-{idx}"),
            "line": line,
            "status": norm_status(e.get("status", "未验证")),
            "claim": str(e.get("claim", "")).strip(),
            "evidence": str(e.get("evidence", "")).strip(),
            "updatedAt": e.get("updatedAt") or now_iso,
        })
    out = {"version": int(proj.get("version") or 1), "lines": lines, "entries": cleaned}
    LIBRARY_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def extract_keywords(text: str, max_kw: int = 12) -> list:
    if not text:
        return []
    raw = str(text).lower()
    freq = {}
    for tok in re.findall(r"[a-z0-9][a-z0-9_.-]{1,24}", raw):
        clean = tok.strip("._-")
        if len(clean) >= 2 and clean not in STOP_WORDS:
            freq[clean] = freq.get(clean, 0) + 2.0
    for run in re.findall(r"[\u4e00-\u9fff]{2,}", raw):
        if len(run) <= 4 and run not in STOP_WORDS:
            freq[run] = freq.get(run, 0) + 2.0
        for i in range(len(run) - 1):
            bi = run[i:i + 2]
            if bi not in STOP_WORDS:
                freq[bi] = freq.get(bi, 0) + 1.0
    ranked = sorted(freq.items(), key=lambda kv: kv[1], reverse=True)
    return [k for k, _ in ranked[:max_kw]]


def search_entries(proj: dict, query: str, limit: int = 5) -> list:
    q_kws = extract_keywords(query, 12)
    if not q_kws:
        return []
    entries = proj.get("entries", [])
    inverted = {}
    for e in entries:
        kws = extract_keywords(f"{e.get('claim', '')} {e.get('evidence', '')} {e.get('line', '')}", 10)
        for idx, kw in enumerate(kws):
            inverted.setdefault(kw, []).append((e["id"], max(0.4, 1.0 - idx * 0.05)))
    total_docs = max(1, len(entries))
    by_id = {e["id"]: e for e in entries}
    scores = {}
    for kw in q_kws:
        postings = inverted.get(kw, [])
        if not postings:
            continue
        idf = math.log(1.0 + total_docs / len(postings))
        for eid, weight in postings:
            boost = STATUS_BOOST.get(by_id[eid]["status"], 1.0)
            scores[eid] = scores.get(eid, 0.0) + weight * idf * boost
    top = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [{**by_id[eid], "score": round(sc, 3)} for eid, sc in top]


def render_checkpoint(proj: dict, query: str = "") -> tuple[str, float]:
    t0 = time.perf_counter()
    by_line = {k: {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0} for k in proj["lines"]}
    for e in proj["entries"]:
        by_line.setdefault(e["line"], {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0})
        by_line[e["line"]][e["status"]] += 1

    l1_lines = [
        f"- L1/{k} ({proj['lines'].get(k, k)}): 成立 {c['成立']} / 边缘 {c['边缘']} / 阴性 {c['阴性']} / 未验证 {c['未验证']}"
        for k, c in by_line.items()
    ]
    neg_lines = [f"- [{e['line']}][阴性/勿重踩] {e['claim']}" for e in proj["entries"] if e["status"] == "阴性"]
    open_lines = [
        f"- [{e['line']}][{e['status']}] {e['claim']}"
        for e in proj["entries"]
        if e["status"] in ("边缘", "未验证")
    ]

    blocks = ["### L0/L1 分级目录与项目进度\n" + "\n".join(l1_lines)]
    if query:
        hits = search_entries(proj, query, 4)
        if hits:
            blocks.append("### IIPS 相关历史召回\n" + "\n".join(f"- [{h['line']}][{h['status']}] {h['claim']}" for h in hits))
    if open_lines:
        blocks.append("### 待推进 / 边缘项\n" + "\n".join(open_lines[:6]))
    if neg_lines:
        blocks.append("### 已否决 / 勿重复尝试\n" + "\n".join(neg_lines[:5]))

    text = '<compacted-summary source="deterministic-checkpoint" engine="iips">\n' + "\n\n".join(blocks) + "\n</compacted-summary>"
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return text, elapsed_ms


def read_live_telemetry() -> dict:
    """Pure local 0-cost parser for the active Antigravity conversation transcript.jsonl."""
    empty = {
        "available": False,
        "conversationId": "",
        "userTurns": 0,
        "modelSteps": 0,
        "latestContextTokens": 0,
        "latestCacheHitPct": 0.0,
        "sessionCacheHitPct": 0.0,
        "totalInputTokens": 0,
        "totalCacheReadTokens": 0,
        "totalOutputTokens": 0,
        "model": "",
    }
    try:
        target = None
        conv_id = os.environ.get("ANTIGRAVITY_CONVERSATION_ID", "").strip()
        if conv_id:
            cand = BRAIN_DIR / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
            if cand.exists():
                target = cand
        if target is None and BRAIN_DIR.exists():
            candidates = list(BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"))
            if candidates:
                target = max(candidates, key=lambda p: p.stat().st_mtime)
        if target is None or not target.exists():
            return empty

        user_turns = 0
        model_steps = 0
        total_in = 0
        total_cache = 0
        total_out = 0
        latest_ctx = 0
        latest_cache_pct = 0.0
        latest_model = ""

        with target.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s)
                except Exception:
                    continue
                rtype = rec.get("type")
                if rtype == "USER_INPUT" and rec.get("source") == "USER_EXPLICIT":
                    user_turns += 1
                elif rtype == "PLANNER_RESPONSE":
                    model_steps += 1
                    inp = int(rec.get("input_tokens") or 0)
                    cache = int(rec.get("cache_read_tokens") or 0)
                    out = int(rec.get("output_tokens") or 0)
                    total_in += inp
                    total_cache += cache
                    total_out += out
                    ctx = inp + cache
                    if ctx > 0:
                        latest_ctx = ctx
                        latest_cache_pct = round((cache / ctx) * 100.0, 1)
                    if rec.get("model"):
                        latest_model = str(rec.get("model"))

        denom = total_in + total_cache
        session_cache_pct = round((total_cache / denom) * 100.0, 1) if denom > 0 else 0.0
        return {
            "available": True,
            "conversationId": target.parent.parent.parent.name[:8],
            "userTurns": user_turns,
            "modelSteps": model_steps,
            "latestContextTokens": latest_ctx,
            "latestCacheHitPct": latest_cache_pct,
            "sessionCacheHitPct": session_cache_pct,
            "totalInputTokens": total_in,
            "totalCacheReadTokens": total_cache,
            "totalOutputTokens": total_out,
            "model": latest_model,
        }
    except Exception:
        return empty


def load_session_modes() -> dict:
    if not MODES_PATH.exists():
        return {}
    try:
        data = json.loads(MODES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_session_mode(conversation_id: str) -> str:
    if not conversation_id:
        return "both"
    modes = load_session_modes()
    m = str(modes.get(conversation_id, "both")).strip().lower()
    return m if m in VALID_MODES else "both"


def set_session_mode(conversation_id: str, mode: str) -> str:
    clean_mode = str(mode or "both").strip().lower()
    if clean_mode not in VALID_MODES:
        raise ValueError(f"Invalid mode: {mode}. Must be one of {VALID_MODES}")
    cid = str(conversation_id or "default").strip() or "default"
    KB_DIR.mkdir(parents=True, exist_ok=True)
    modes = load_session_modes()
    modes[cid] = clean_mode
    MODES_PATH.write_text(json.dumps(modes, ensure_ascii=False, indent=2), encoding="utf-8")
    return clean_mode


def build_state_payload(query: str = "") -> dict:
    proj = load_project()
    cp_text, render_ms = render_checkpoint(proj, query)
    counts = {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0}
    for e in proj["entries"]:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    active_total = len(proj["entries"]) - counts["阴性"]
    progress_pct = round((counts["成立"] / active_total) * 100) if active_total > 0 else 0
    telemetry = read_live_telemetry()
    conv_id = telemetry.get("conversationId") or "default"
    session_mode = get_session_mode(conv_id)
    est_cp_tokens = max(1, round(len(cp_text) / 2.2))
    base_ctx = telemetry["latestContextTokens"] if telemetry["latestContextTokens"] > 0 else 12000
    est_saved_pct = max(0.0, round((1 - est_cp_tokens / base_ctx) * 100, 1))
    return {
        "project": proj,
        "checkpointText": cp_text,
        "libraryPath": str(LIBRARY_PATH),
        "notesPath": str(NOTES_PATH),
        "telemetry": telemetry,
        "sessionMode": session_mode,
        "stats": {
            "counts": counts,
            "progressPct": progress_pct,
            "totalLines": len(proj["lines"]),
            "totalEntries": len(proj["entries"]),
            "renderMs": render_ms,
            "checkpointChars": len(cp_text),
            "estCheckpointTokens": est_cp_tokens,
            "estSavedPctVsContext": est_saved_pct,
            "llmCalls": 0,
        },
    }


TOOLS = [
    {
        "name": "open_mindmap",
        "title": "IIPS 脑图与知识库",
        "description": "Open the interactive IIPS Mind-Map, personal knowledge base (project progress), and 0-cost checkpoint stats panel.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional keyword query to highlight in the mind-map."}
            },
        },
        "_meta": {
            "ui": {"resourceUri": APP_URI},
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "IIPS 脑图与知识库"},
                    {"type": "global", "title": "IIPS 脑图与知识库"},
                ]
            },
        },
    },
    {
        "name": "iips_search",
        "title": "IIPS 关键词检索",
        "description": "Search the personal knowledge base using the IIPS inverted index with epistemic status weighting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (Chinese or English)."},
                "limit": {"type": "integer", "description": "Max results (default 5)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "iips_render_checkpoint",
        "title": "渲染 IIPS 检查点",
        "description": "Render a deterministic 0-LLM-cost <compacted-summary> checkpoint from the personal knowledge base.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional active topic/question."}
            },
        },
    },
    {
        "name": "app_load_state",
        "title": "Load KB State (App)",
        "description": "App-only tool to fetch the latest library.json state and 0-cost stats.",
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_save_project",
        "title": "Save KB Project (App)",
        "description": "App-only tool to persist library.json edits eagerly to disk.",
        "inputSchema": {
            "type": "object",
            "properties": {"project": {"type": "object"}},
            "required": ["project"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_set_session_mode",
        "title": "Set Per-Conversation Mode (App)",
        "description": "App-only tool to switch this conversation between off (official), template (checkpoint only), and both (hybrid).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {"type": "string"},
                "mode": {"type": "string", "enum": ["off", "template", "both"]},
            },
            "required": ["mode"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
]


def handle_tool(name: str, args: dict) -> dict:
    args = args or {}
    if name == "open_mindmap":
        payload = build_state_payload(args.get("query", ""))
        st = payload["stats"]
        summary = (
            f"已加载 IIPS 个人知识库（总进度 {st['progressPct']}%，共 {st['totalLines']} 条主线 / "
            f"{st['totalEntries']} 条记录，阴性防踩坑 {st['counts']['阴性']} 条，本地渲染耗时 {st['renderMs']} ms，0 模型花销）。"
        )
        return {
            "content": [{"type": "text", "text": summary}],
            "structuredContent": payload,
        }

    if name == "iips_search":
        proj = load_project()
        hits = search_entries(proj, args.get("query", ""), int(args.get("limit") or 5))
        return {
            "content": [{"type": "text", "text": json.dumps({"query": args.get("query", ""), "hits": hits}, ensure_ascii=False, indent=2)}],
            "structuredContent": {"hits": hits},
        }

    if name == "iips_render_checkpoint":
        payload = build_state_payload(args.get("query", ""))
        return {
            "content": [{"type": "text", "text": payload["checkpointText"]}],
            "structuredContent": payload,
        }

    if name == "app_load_state":
        payload = build_state_payload(args.get("query", ""))
        return {
            "content": [{"type": "text", "text": "ok"}],
            "structuredContent": payload,
        }

    if name == "app_save_project":
        saved = save_project(args.get("project", {}))
        payload = build_state_payload("")
        payload["project"] = saved
        return {
            "content": [{"type": "text", "text": "saved"}],
            "structuredContent": payload,
        }

    if name == "app_set_session_mode":
        tel = read_live_telemetry()
        cid = args.get("conversationId") or tel.get("conversationId") or "default"
        new_mode = set_session_mode(cid, args.get("mode", "both"))
        payload = build_state_payload("")
        payload["sessionMode"] = new_mode
        return {
            "content": [{"type": "text", "text": f"mode={new_mode}"}],
            "structuredContent": payload,
        }

    raise ValueError(f"Unknown tool: {name}")


def send(msg: dict) -> None:
    sys.stdout.write(json.dumps(msg, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    for line in sys.stdin:
        trimmed = line.strip()
        if not trimmed:
            continue
        try:
            req = json.loads(trimmed)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}
        if req_id is None:
            continue  # notification

        try:
            if method == "initialize":
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}, "resources": {}},
                        "serverInfo": {"name": "compaction-checkpoint-app", "version": "0.5.0"},
                    },
                })
            elif method == "tools/list":
                send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            elif method == "resources/list":
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "resources": [
                            {
                                "uri": APP_URI,
                                "name": "IIPS 脑图与知识库",
                                "mimeType": "text/html;profile=mcp-app",
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                })
            elif method == "resources/read":
                uri = params.get("uri")
                if uri != APP_URI:
                    raise ValueError(f"Unknown resource URI: {uri}")
                html = HTML_PATH.read_text(encoding="utf-8")
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "contents": [
                            {
                                "uri": APP_URI,
                                "mimeType": "text/html;profile=mcp-app",
                                "text": html,
                                "_meta": {"ui": {"prefersBorder": False}},
                            }
                        ]
                    },
                })
            elif method == "tools/call":
                res = handle_tool(params.get("name", ""), params.get("arguments") or {})
                send({"jsonrpc": "2.0", "id": req_id, "result": res})
            else:
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
        except Exception as exc:
            send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": str(exc)},
            })


if __name__ == "__main__":
    main()
