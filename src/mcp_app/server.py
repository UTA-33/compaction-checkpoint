#!/usr/bin/env python3
"""
Canonical Zero-Dependency Python Backend & MCP App Server for Compaction Checkpoint (IIPS)

Design Principles (v0.5.1+):
  1. Provenance vs. Verification Separation:
     - `recordType`: "fact" | "turn_observation" | "tool_result"
     - `verificationStatus` (mapped to CN status):
         "verified" ("成立") | "partial" ("边缘") | "rejected" ("阴性") | "unverified" ("未验证")
     - Ordinary conversation turns default to `unverified` and are NEVER auto-promoted to `verified`.
  2. Fail-Closed Persistence & Data Safety:
     - Corrupted JSON raises `CorruptedStoreError` instead of silently returning defaults (prevents overwriting history).
     - All disk writes use temporary file + flush/fsync + `os.replace()` for atomic replacement.
     - Path containment guard blocks writes outside `KB_DIR`.
     - Common secrets/tokens are redacted before writing L3 JSONL archives.
  3. Full Feature Parity in One Canonical Backend:
     - L3 JSONL fail-closed archiving (`archive_messages`)
     - Per-turn consolidation (`consolidate_turn`) with session isolation
     - 22% size guard (`checkpoint_fits`)
     - IIPS keyword extraction + IDF + epistemic-status-weighted retrieval (`search_entries`)
     - Live local transcript telemetry (0 LLM calls) + per-conversation mode switch
"""

import json
import math
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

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
TURNS_PATH = KB_DIR / ".checkpoints" / "turns.json"
SNAPSHOT_DIR = KB_DIR / ".checkpoints" / "snapshots"
ARCHIVE_DIR = KB_DIR / "archive" / "checkpoints"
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
CN_TO_EN_STATUS = {
    "成立": "verified",
    "边缘": "partial",
    "阴性": "rejected",
    "未验证": "unverified",
}
STATUS_BOOST = {"阴性": 1.35, "成立": 1.2, "边缘": 1.15, "未验证": 1.0}

SECRET_PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._-]{16,}"), r"\1[REDACTED_TOKEN]"),
]


class CorruptedStoreError(RuntimeError):
    """Raised when an existing local JSON store cannot be parsed; refuses silent overwrite."""


class PathBoundaryError(ValueError):
    """Raised when a requested path escapes the configured root boundary."""


def redact_secrets(text: str) -> str:
    out = str(text or "")
    for pat, repl in SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def ensure_within_root(target: Path, root: Path) -> Path:
    resolved_root = root.resolve()
    resolved_target = target.resolve()
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as exc:
        raise PathBoundaryError(f"Path '{resolved_target}' escapes allowed root '{resolved_root}'") from exc
    return resolved_target


def atomic_write_text(file_path: Path, content: str, allowed_root: Path | None = None) -> None:
    if allowed_root is not None:
        ensure_within_root(file_path, allowed_root)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = file_path.with_name(f"{file_path.name}.tmp.{os.getpid()}.{time.time_ns()}")
    try:
        with tmp_path.open("w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, file_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def atomic_write_json(file_path: Path, data: object, allowed_root: Path | None = None) -> None:
    atomic_write_text(file_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", allowed_root=allowed_root)


def read_json_strict(file_path: Path, missing_factory):
    if not file_path.exists():
        return missing_factory()
    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise CorruptedStoreError(
            f"Refusing to overwrite corrupted JSON file '{file_path}': {exc}"
        ) from exc


def norm_status(raw: str) -> str:
    if not raw:
        return "未验证"
    s = str(raw).strip()
    return STATUS_MAP.get(s.lower(), STATUS_MAP.get(s, "未验证"))


def norm_key(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip().lower())


def default_project() -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "version": 2,
        "lines": {
            "core": "主线 core：通用 IIPS 检查点引擎",
            "antigravity": "主线 antigravity：Antigravity 侧边栏插件与脑图",
            "showcase": "主线 showcase：证据建设与对外发布",
        },
        "entries": [
            {
                "id": "core-iips",
                "line": "core",
                "recordType": "fact",
                "status": "成立",
                "verificationStatus": "verified",
                "provenance": "human_review",
                "claim": "Python 正式核心已完成原子写入、损坏拒覆盖、L3 归档与 IIPS 倒排检索",
                "evidence": "src/mcp_app/server.py & tests/test_server.py",
                "scope": "本地单机工作区场景",
                "updatedAt": now_iso,
                "history": [],
            },
            {
                "id": "vector-neg",
                "line": "core",
                "recordType": "fact",
                "status": "阴性",
                "verificationStatus": "rejected",
                "provenance": "human_review",
                "claim": "无状态纯向量召回无法可靠阻止模型重复尝试已否决方案",
                "evidence": "未区分 verified/rejected 状态时易召回历史废案",
                "scope": "缺乏显式状态过滤的长程研究对话",
                "updatedAt": now_iso,
                "history": [],
            },
        ],
    }


def normalize_entry(raw: dict, idx: int, now_iso: str) -> dict | None:
    if not isinstance(raw, dict):
        return None
    claim = str(raw.get("claim", "")).strip()
    if not claim:
        return None
    record_type = str(raw.get("recordType") or "fact").strip()
    if record_type not in ("fact", "turn_observation", "tool_result"):
        record_type = "fact"
    # Guardrail: ordinary turn observations are NEVER auto-promoted to verified
    raw_status = raw.get("status") or raw.get("verificationStatus") or "未验证"
    status = norm_status(raw_status)
    if record_type == "turn_observation" and raw.get("provenance") != "human_review" and status == "成立":
        status = "未验证"
    provenance = str(raw.get("provenance") or ("user" if record_type == "fact" else "assistant")).strip()
    history = raw.get("history") if isinstance(raw.get("history"), list) else []
    return {
        "id": str(raw.get("id") or f"e-{idx + 1}"),
        "line": str(raw.get("line") or "default").strip() or "default",
        "recordType": record_type,
        "status": status,
        "verificationStatus": CN_TO_EN_STATUS[status],
        "provenance": provenance,
        "claim": claim,
        "evidence": str(raw.get("evidence", "")).strip(),
        "scope": str(raw.get("scope", "")).strip(),
        "updatedAt": str(raw.get("updatedAt") or now_iso),
        "history": history,
    }


def load_project() -> dict:
    if not LIBRARY_PATH.exists():
        KB_DIR.mkdir(parents=True, exist_ok=True)
        proj = default_project()
        atomic_write_json(LIBRARY_PATH, proj, allowed_root=KB_DIR)
        return proj

    data = read_json_strict(LIBRARY_PATH, default_project)
    if not isinstance(data, dict):
        raise CorruptedStoreError(f"Expected JSON object in '{LIBRARY_PATH}'")

    lines = dict(data.get("lines")) if isinstance(data.get("lines"), dict) else {}
    raw_entries = data.get("entries") if isinstance(data.get("entries"), list) else []
    now_iso = datetime.now(timezone.utc).isoformat()
    cleaned_entries = []
    for idx, item in enumerate(raw_entries):
        entry = normalize_entry(item, idx, now_iso)
        if not entry:
            continue
        if entry["line"] not in lines:
            lines[entry["line"]] = entry["line"]
        cleaned_entries.append(entry)

    # Backward-compatible C1 conversation layer
    raw_convs = data.get("conversations") if isinstance(data.get("conversations"), dict) else {}
    conversations = {}
    assigned_lines = set()
    for cid, cobj in raw_convs.items():
        if not isinstance(cobj, dict):
            continue
        c_lines = [str(k).strip() for k in (cobj.get("lines") or []) if str(k).strip() in lines]
        assigned_lines.update(c_lines)
        conversations[str(cid)] = {
            "id": str(cid),
            "title": str(cobj.get("title") or cid).strip(),
            "lines": c_lines,
        }

    unassigned = [k for k in lines.keys() if k not in assigned_lines]
    if unassigned or not conversations:
        default_cid = "bafb2d81" if "bafb2d81" in conversations else (next(iter(conversations), "bafb2d81"))
        if default_cid not in conversations:
            conversations[default_cid] = {
                "id": default_cid,
                "title": "主对话 · Compaction Checkpoint",
                "lines": [],
            }
        for k in unassigned:
            if k not in conversations[default_cid]["lines"]:
                conversations[default_cid]["lines"].append(k)

    return {
        "version": max(3, int(data.get("version") or 3)),
        "conversations": conversations,
        "lines": lines,
        "entries": cleaned_entries,
    }


def create_snapshot(reason: str = "update") -> dict | None:
    """Save an immutable snapshot of current library.json before mutation for 1-click rollback."""
    if not LIBRARY_PATH.exists():
        return None
    try:
        ensure_within_root(SNAPSHOT_DIR, KB_DIR)
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        raw_text = LIBRARY_PATH.read_text(encoding="utf-8")
        snap_id = f"snap-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S-%fZ')}"
        meta = {
            "id": snap_id,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "reason": str(reason or "update")[:80],
            "project": json.loads(raw_text),
        }
        atomic_write_json(SNAPSHOT_DIR / f"{snap_id}.json", meta, allowed_root=KB_DIR)
        # Keep latest 20 snapshots
        snaps = sorted(SNAPSHOT_DIR.glob("snap-*.json"), key=lambda p: p.name, reverse=True)
        for old in snaps[20:]:
            try:
                old.unlink()
            except OSError:
                pass
        return {"id": snap_id, "createdAt": meta["createdAt"], "reason": meta["reason"]}
    except Exception:
        return None


def list_snapshots(limit: int = 10) -> list[dict]:
    if not SNAPSHOT_DIR.exists():
        return []
    snaps = sorted(SNAPSHOT_DIR.glob("snap-*.json"), key=lambda p: p.name, reverse=True)[:limit]
    out = []
    for p in snaps:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            proj = d.get("project") or {}
            out.append({
                "id": d.get("id") or p.stem,
                "createdAt": d.get("createdAt") or "",
                "reason": d.get("reason") or "update",
                "entries": len(proj.get("entries") or []),
                "lines": len(proj.get("lines") or {}),
            })
        except Exception:
            continue
    return out


def rollback_snapshot(snapshot_id: str | None = None) -> dict:
    """Atomically restore library.json from the given snapshot (or most recent snapshot if omitted)."""
    if not SNAPSHOT_DIR.exists():
        return {"ok": False, "error": "No snapshots available"}
    snaps = sorted(SNAPSHOT_DIR.glob("snap-*.json"), key=lambda p: p.name, reverse=True)
    if not snaps:
        return {"ok": False, "error": "No snapshots available"}
    target = None
    if snapshot_id:
        safe_id = re.sub(r"[^A-Za-z0-9_.-]", "", str(snapshot_id))
        cand = SNAPSHOT_DIR / f"{safe_id}.json"
        if cand.exists():
            target = cand
    else:
        target = snaps[0]
    if target is None or not target.exists():
        return {"ok": False, "error": f"Snapshot not found: {snapshot_id}"}
    ensure_within_root(target, KB_DIR)
    data = json.loads(target.read_text(encoding="utf-8"))
    proj = data.get("project")
    if not isinstance(proj, dict):
        return {"ok": False, "error": "Invalid snapshot payload"}
    # Save a pre-rollback snapshot so even rollback itself can be undone
    create_snapshot(reason=f"pre-rollback:{target.stem}")
    atomic_write_json(LIBRARY_PATH, proj, allowed_root=KB_DIR)
    return {"ok": True, "restoredId": target.stem, "reason": data.get("reason", "")}


def read_l3_archives(limit: int = 8) -> list[dict]:
    """Read recent secret-redacted L3 JSONL archive previews for the Evidence Navigator."""
    if not ARCHIVE_DIR.exists():
        return []
    files = sorted(ARCHIVE_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    out = []
    for p in files:
        try:
            ensure_within_root(p, KB_DIR)
            raw_lines = [ln for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
            preview = []
            for ln in raw_lines[:3]:
                try:
                    obj = json.loads(ln)
                    role = obj.get("role", "msg") if isinstance(obj, dict) else "raw"
                    content = obj.get("content", str(obj)) if isinstance(obj, dict) else str(obj)
                    preview.append(f"[{role}] {str(content).replace(chr(10), ' ')[:110]}")
                except Exception:
                    preview.append(ln[:110])
            out.append({
                "file": p.name,
                "count": len(raw_lines),
                "bytes": p.stat().st_size,
                "preview": preview,
            })
        except Exception:
            continue
    return out


def save_project(proj: dict, reason: str = "edit") -> dict:
    # Fail-closed check: if existing library.json is corrupted, refuse to silently overwrite it!
    existing_by_id = {}
    if LIBRARY_PATH.exists():
        prev = load_project()
        existing_by_id = {e["id"]: e for e in prev.get("entries", [])}
        create_snapshot(reason=reason)

    lines = dict(proj.get("lines")) if isinstance(proj.get("lines"), dict) else {}
    raw_entries = proj.get("entries") if isinstance(proj.get("entries"), list) else []
    now_iso = datetime.now(timezone.utc).isoformat()
    cleaned = []
    for idx, item in enumerate(raw_entries):
        entry = normalize_entry(item, idx, now_iso)
        if not entry:
            continue
        if entry["line"] not in lines:
            lines[entry["line"]] = entry["line"]
        # Preserve status/evidence change history instead of silently discarding prior evidence
        old = existing_by_id.get(entry["id"])
        if old and (old["status"] != entry["status"] or old["evidence"] != entry["evidence"]):
            hist = list(old.get("history") or [])
            hist.append({
                "at": now_iso,
                "prevStatus": old["status"],
                "newStatus": entry["status"],
                "prevEvidence": old["evidence"],
            })
            entry["history"] = hist[-10:]
            entry["updatedAt"] = now_iso
        cleaned.append(entry)

    raw_convs = proj.get("conversations") if isinstance(proj.get("conversations"), dict) else {}
    conversations = {}
    assigned = set()
    for cid, cobj in raw_convs.items():
        if not isinstance(cobj, dict):
            continue
        c_lines = [str(k).strip() for k in (cobj.get("lines") or []) if str(k).strip() in lines]
        assigned.update(c_lines)
        conversations[str(cid)] = {
            "id": str(cid),
            "title": str(cobj.get("title") or cid).strip(),
            "lines": c_lines,
        }
    unassigned = [k for k in lines.keys() if k not in assigned]
    if unassigned or not conversations:
        default_cid = next(iter(conversations), "bafb2d81")
        if default_cid not in conversations:
            conversations[default_cid] = {"id": default_cid, "title": "主对话 · Compaction Checkpoint", "lines": []}
        for k in unassigned:
            if k not in conversations[default_cid]["lines"]:
                conversations[default_cid]["lines"].append(k)

    out = {
        "version": max(3, int(proj.get("version") or 3)),
        "conversations": conversations,
        "lines": lines,
        "entries": cleaned,
    }
    atomic_write_json(LIBRARY_PATH, out, allowed_root=KB_DIR)
    return out


def archive_messages(messages: list, session_id: str = "default", archive_dir: Path | None = None) -> dict:
    target_dir = archive_dir or ARCHIVE_DIR
    try:
        ensure_within_root(target_dir, KB_DIR)
        target_dir.mkdir(parents=True, exist_ok=True)
        sid8 = re.sub(r"[^A-Za-z0-9_-]", "", str(session_id or "default"))[:8] or "default"
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ")
        file_path = target_dir / f"{sid8}-{stamp}.jsonl"
        sanitized_lines = []
        for m in messages:
            if isinstance(m, dict):
                copy_m = dict(m)
                if isinstance(copy_m.get("content"), str):
                    copy_m["content"] = redact_secrets(copy_m["content"])
                sanitized_lines.append(json.dumps(copy_m, ensure_ascii=False))
            else:
                sanitized_lines.append(json.dumps(redact_secrets(str(m)), ensure_ascii=False))
        content = ("\n".join(sanitized_lines) + "\n") if sanitized_lines else ""
        atomic_write_text(file_path, content, allowed_root=KB_DIR)
        return {"ok": True, "filePath": str(file_path), "count": len(sanitized_lines)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def estimate_message_chars(messages: list) -> int:
    total = 0
    for m in messages or []:
        if isinstance(m, dict):
            c = m.get("content", "")
            if isinstance(c, str):
                total += len(c)
            elif isinstance(c, list):
                total += sum(len(str(p.get("text", "") if isinstance(p, dict) else p)) for p in c)
    return total


def checkpoint_fits(rendered_text: str, replaced_messages: list, max_ratio: float = 0.22) -> bool:
    shadow_chars = estimate_message_chars(replaced_messages)
    if shadow_chars <= 0:
        return True
    return len(rendered_text) <= shadow_chars * max_ratio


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


def load_turns() -> list:
    data = read_json_strict(TURNS_PATH, list)
    if not isinstance(data, list):
        raise CorruptedStoreError(f"Expected JSON array in '{TURNS_PATH}'")
    return data


def consolidate_turn(
    session_id: str = "default",
    line: str = "default",
    user_message: str = "",
    assistant_message: str = "",
    facts: list | None = None,
) -> dict:
    """
    Archive turn to L3 JSONL (fail-closed), record an UNVERIFIED turn_observation
    scoped to `session_id`, optionally merge explicit facts, and render checkpoint.
    """
    turn_messages = []
    if user_message:
        turn_messages.append({"role": "user", "content": user_message})
    if assistant_message:
        turn_messages.append({"role": "assistant", "content": assistant_message})

    archived = archive_messages(turn_messages, session_id=session_id)
    if not archived["ok"]:
        return {"ok": False, "stage": "archive", "error": archived["error"]}

    # Fail-closed read of existing stores
    proj = load_project()
    turns = load_turns()

    now_iso = datetime.now(timezone.utc).isoformat()
    if facts:
        by_key = {(e["line"], norm_key(e["claim"])): idx for idx, e in enumerate(proj["entries"])}
        for f in facts:
            if not isinstance(f, dict) or not str(f.get("claim", "")).strip():
                continue
            f_line = str(f.get("line") or line or "default").strip() or "default"
            if f_line not in proj["lines"]:
                proj["lines"][f_line] = f_line
            st = norm_status(f.get("status", "未验证"))
            key = (f_line, norm_key(f["claim"]))
            if key in by_key:
                idx = by_key[key]
                proj["entries"][idx]["status"] = st
                proj["entries"][idx]["verificationStatus"] = CN_TO_EN_STATUS[st]
                if f.get("evidence"):
                    proj["entries"][idx]["evidence"] = str(f["evidence"]).strip()
                if f.get("scope"):
                    proj["entries"][idx]["scope"] = str(f["scope"]).strip()
            else:
                proj["entries"].append({
                    "id": str(f.get("id") or f"f-{int(time.time())}-{len(proj['entries']) + 1}"),
                    "line": f_line,
                    "recordType": "fact",
                    "status": st,
                    "verificationStatus": CN_TO_EN_STATUS[st],
                    "provenance": str(f.get("provenance") or "assistant"),
                    "claim": str(f["claim"]).strip(),
                    "evidence": str(f.get("evidence", "")).strip(),
                    "scope": str(f.get("scope", "")).strip(),
                    "updatedAt": now_iso,
                    "history": [],
                })
        proj = save_project(proj)

    combined = redact_secrets(f"{user_message}\n{assistant_message}".strip())
    keywords = extract_keywords(combined, 12)
    turn_node = {
        "id": f"turn:{str(session_id)[:8]}:{len(turns) + 1}",
        "sessionId": str(session_id or "default"),
        "line": str(line or "default"),
        "recordType": "turn_observation",
        "status": "未验证",
        "verificationStatus": "unverified",
        "provenance": "assistant",
        "title": re.sub(r"\s+", " ", redact_secrets(user_message or assistant_message))[:100],
        "snippet": re.sub(r"\s+", " ", redact_secrets(assistant_message or user_message))[:180],
        "keywords": keywords,
        "l3Ref": {"filePath": archived["filePath"], "count": archived["count"]},
        "createdAt": now_iso,
    }
    turns.append(turn_node)
    atomic_write_json(TURNS_PATH, turns, allowed_root=KB_DIR)

    cp_text, render_ms = render_checkpoint(proj, query=user_message, session_id=session_id, turns=turns)
    return {
        "ok": True,
        "turnId": turn_node["id"],
        "recordType": turn_node["recordType"],
        "verificationStatus": turn_node["verificationStatus"],
        "keywords": keywords,
        "archiveFile": archived["filePath"],
        "renderMs": render_ms,
        "checkpoint": cp_text,
    }


def search_entries(proj: dict, query: str, limit: int = 5, session_id: str | None = None, turns: list | None = None) -> list:
    q_kws = extract_keywords(query, 12)
    if not q_kws:
        return []

    docs = []
    for e in proj.get("entries", []):
        docs.append({
            **e,
            "searchText": f"{e.get('claim', '')} {e.get('evidence', '')} {e.get('scope', '')} {e.get('line', '')}",
        })
    for t in (turns or []):
        if session_id and t.get("sessionId") != session_id:
            continue
        docs.append({
            "id": t["id"],
            "line": t.get("line", "default"),
            "recordType": t.get("recordType", "turn_observation"),
            "status": t.get("status", "未验证"),
            "verificationStatus": t.get("verificationStatus", "unverified"),
            "claim": t.get("title", t["id"]),
            "evidence": t.get("snippet", ""),
            "l3Ref": t.get("l3Ref"),
            "searchText": f"{t.get('title', '')} {t.get('snippet', '')} {' '.join(t.get('keywords', []))}",
        })

    inverted = {}
    for d in docs:
        kws = extract_keywords(d["searchText"], 12)
        for idx, kw in enumerate(kws):
            inverted.setdefault(kw, []).append((d["id"], max(0.4, 1.0 - idx * 0.05)))

    total_docs = max(1, len(docs))
    by_id = {d["id"]: d for d in docs}
    scores = {}
    for kw in q_kws:
        postings = inverted.get(kw, [])
        if not postings:
            continue
        idf = math.log(1.0 + total_docs / len(postings))
        for did, weight in postings:
            doc = by_id[did]
            boost = STATUS_BOOST.get(doc["status"], 1.0)
            scores[did] = scores.get(did, 0.0) + weight * idf * boost

    top = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    results = []
    for did, sc in top:
        clean = {k: v for k, v in by_id[did].items() if k != "searchText"}
        clean["score"] = round(sc, 3)
        results.append(clean)
    return results


def _provenance_tag(entry: dict) -> str:
    p = str(entry.get("provenance") or "user").strip().lower()
    if p in ("human", "human_review", "user"):
        return "human"
    if p in ("agent", "model", "llm"):
        return "agent"
    return p or "user"


def render_checkpoint(proj: dict, query: str = "", session_id: str | None = None, turns: list | None = None) -> tuple[str, float]:
    t0 = time.perf_counter()
    by_line = {k: {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0} for k in proj["lines"]}
    for e in proj["entries"]:
        by_line.setdefault(e["line"], {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0})
        by_line[e["line"]][e["status"]] += 1

    l1_lines = [
        f"- L1/{k} ({proj['lines'].get(k, k)}): 成立 {c['成立']} / 边缘 {c['边缘']} / 阴性 {c['阴性']} / 未验证 {c['未验证']}"
        for k, c in by_line.items()
    ]
    neg_lines = [
        f"- [{e['line']}][阴性/勿重踩][{_provenance_tag(e)}] {e['claim']}" + (f" (条件: {e['scope']})" if e.get("scope") else "")
        for e in proj["entries"]
        if e["status"] == "阴性"
    ]
    open_lines = [
        f"- [{e['line']}][{e['status']}][{_provenance_tag(e)}] {e['claim']}"
        for e in proj["entries"]
        if e["status"] in ("边缘", "未验证")
    ]

    blocks = ["### L0/L1 分级目录与台账状态\n" + "\n".join(l1_lines)]
    if query:
        hits = search_entries(proj, query, limit=4, session_id=session_id, turns=turns)
        if hits:
            blocks.append(
                "### IIPS 关键词召回\n"
                + "\n".join(
                    f"- [{h['line']}][{h['status']}][{h.get('recordType', 'fact')}][{_provenance_tag(h)}] {h['claim']}"
                    for h in hits
                )
            )
    if open_lines:
        blocks.append("### 待推进 / 边缘项\n" + "\n".join(open_lines[:6]))
    if neg_lines:
        blocks.append("### 已否决 / 勿重复尝试\n" + "\n".join(neg_lines[:5]))

    text = '<compacted-summary source="deterministic-checkpoint" engine="iips">\n' + "\n\n".join(blocks) + "\n</compacted-summary>"
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return text, elapsed_ms


def load_session_modes() -> dict:
    data = read_json_strict(MODES_PATH, dict)
    if not isinstance(data, dict):
        raise CorruptedStoreError(f"Expected JSON object in '{MODES_PATH}'")
    return data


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
    modes = load_session_modes()
    modes[cid] = clean_mode
    atomic_write_json(MODES_PATH, modes, allowed_root=KB_DIR)
    return clean_mode


def read_live_telemetry() -> dict:
    """Pure local parser for the active Antigravity conversation transcript.jsonl (0 LLM calls)."""
    empty = {
        "available": False,
        "source": "none",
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
            "source": "live_transcript",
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


def build_modular_bundle(proj: dict, line_keys: list[str], mode: str = "new", custom_goal: str = "") -> dict:
    """
    Build a deterministic, modular checkpoint package for 1 or more selected L1 workstreams.
    Used for:
      - Starting a new conversation from 1 line
      - Merging multiple lines into a new cross-workstream conversation
      - Extracting & injecting selected line(s) into the current or another conversation
    """
    selected = [str(k).strip() for k in (line_keys or []) if str(k).strip() in proj.get("lines", {})]
    if not selected:
        selected = list(proj.get("lines", {}).keys())

    labels = [f"{k} ({proj['lines'].get(k, k)})" for k in selected]
    entries = [e for e in proj.get("entries", []) if e.get("line") in selected]

    verified = [e for e in entries if e["status"] == "成立"]
    open_items = [e for e in entries if e["status"] in ("边缘", "未验证")]
    rejected = [e for e in entries if e["status"] == "阴性"]

    header = (
        f"请基于以下合并主线上下文开展新任务（涉及主线: {', '.join(selected)}）："
        if len(selected) > 1
        else f"请基于以下主线检查点继续推进（主线: {selected[0]}）："
    )
    if custom_goal.strip():
        header += f"\n本轮聚焦目标：{custom_goal.strip()}"

    sections = [
        "### 选定主线 (Selected Workstreams)\n" + "\n".join(f"- {lbl}" for lbl in labels)
    ]
    if verified:
        sections.append(
            "### 已验证结论 (Verified)\n"
            + "\n".join(f"- [{e['line']}] {e['claim']}" + (f" (证据: {e['evidence']})" if e.get("evidence") else "") for e in verified)
        )
    if open_items:
        sections.append(
            "### 待推进 / 边缘项 (Open / Partial)\n"
            + "\n".join(f"- [{e['line']}][{e['status']}] {e['claim']}" for e in open_items)
        )
    if rejected:
        sections.append(
            "### 已否决 / 勿重复尝试 (Rejected — Do Not Repeat)\n"
            + "\n".join(
                f"- [{e['line']}][阴性] {e['claim']}" + (f" (适用条件: {e['scope']})" if e.get("scope") else "")
                for e in rejected
            )
        )

    summary_block = (
        f'<compacted-summary source="deterministic-checkpoint" engine="iips" lines="{",".join(selected)}">\n'
        + "\n\n".join(sections)
        + "\n</compacted-summary>"
    )
    prompt_text = f"{header}\n\n{summary_block}"
    return {
        "lines": selected,
        "title": f"IIPS: {' + '.join(selected)}",
        "promptText": prompt_text,
        "summaryBlock": summary_block,
        "chars": len(prompt_text),
        "estTokens": max(1, round(len(prompt_text) / 2.2)),
        "counts": {"verified": len(verified), "open": len(open_items), "rejected": len(rejected)},
    }


def spawn_antigravity_conversation(title: str, prompt_text: str, tags: list[str] | None = None) -> dict:
    """Fallback server-side ConversationService/CreateConversation call."""
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not ls_addr or not csrf:
        return {"ok": False, "error": "ConversationService env vars not available in MCP subprocess"}
    url = f"http://{ls_addr}/product.v1.ConversationService/CreateConversation"
    body = {
        "title": title[:80],
        "tags": tags or ["iips-checkpoint"],
        "prompt": [{"text": prompt_text}],
    }
    proj_id = os.environ.get("ANTIGRAVITY_PROJECT_ID", "").strip()
    if proj_id:
        body["projectId"] = proj_id
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            conv = data.get("conversation") or {}
            return {"ok": True, "conversationId": conv.get("id") or conv.get("conversationId") or ""}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fetch_antigravity_conversation_titles() -> dict[str, str]:
    """Query local Antigravity ConversationService/ListConversations for real user-visible titles (0 LLM calls)."""
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
    if not ls_addr or not csrf:
        return {}
    url = f"http://{ls_addr}/product.v1.ConversationService/ListConversations"
    req = urllib.request.Request(
        url,
        data=b'{"pageSize": 50, "includeArchived": false}',
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": csrf,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        mapping: dict[str, str] = {}
        for c in data.get("conversations") or []:
            fid = str(c.get("id") or "").strip()
            if not fid:
                continue
            ann = c.get("annotations") or {}
            st = c.get("state") or {}
            t = str(ann.get("title") or st.get("summary") or "").strip()
            if t:
                mapping[fid] = t[:50]
                mapping[fid[:8]] = t[:50]
        return mapping
    except Exception:
        return {}


def _find_transcript_for_conv(conv_id: str) -> Path | None:
    if not BRAIN_DIR.exists() or not conv_id:
        return None
    direct = BRAIN_DIR / conv_id / ".system_generated" / "logs" / "transcript.jsonl"
    if direct.exists():
        return direct
    for p in BRAIN_DIR.glob(f"{conv_id}*/.system_generated/logs/transcript.jsonl"):
        return p
    return None


def inspect_conversation_transcript(transcript_path: Path) -> dict:
    """Pure local 0-cost parser for one conversation's transcript.jsonl + brain markdown artifacts."""
    full_id = transcript_path.parent.parent.parent.name
    short_id = full_id[:8]
    turns = 0
    steps = 0
    latest_ctx = 0
    has_user_request_tag = False
    first_prompt = ""
    milestones = []

    try:
        with transcript_path.open("r", encoding="utf-8", errors="replace") as f:
            for ln in f:
                s = ln.strip()
                if not s:
                    continue
                try:
                    rec = json.loads(s)
                except Exception:
                    continue
                rtype = rec.get("type")
                if rtype == "USER_INPUT" and rec.get("source") == "USER_EXPLICIT":
                    raw_c = str(rec.get("content") or "")
                    if "<USER_REQUEST>" in raw_c:
                        has_user_request_tag = True
                    turns += 1
                    m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw_c, re.S)
                    clean = (m.group(1) if m else raw_c).strip()
                    clean = re.sub(r"[#`*]+", "", clean)
                    clean = re.sub(r"\s+", " ", clean).strip()
                    if clean and not first_prompt:
                        first_prompt = clean[:42]
                    # Keep substantive user milestones (skip tiny acks like "继续"/"好了"/"ok")
                    if len(clean) >= 10 and not clean.startswith("/"):
                        milestones.append({
                            "turnIndex": turns,
                            "text": clean[:120],
                        })
                elif rtype == "PLANNER_RESPONSE":
                    steps += 1
                    ctx = int(rec.get("input_tokens") or 0) + int(rec.get("cache_read_tokens") or 0)
                    if ctx > 0:
                        latest_ctx = ctx
    except Exception:
        pass

    brain_folder = transcript_path.parent.parent.parent
    artifacts = []
    try:
        for md in sorted(brain_folder.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)[:6]:
            artifacts.append(md.name)
    except Exception:
        pass

    return {
        "id": short_id,
        "fullId": full_id,
        "userTurns": turns,
        "modelSteps": steps,
        "latestContextTokens": latest_ctx,
        "hasUserRequestTag": has_user_request_tag,
        "firstPrompt": first_prompt,
        "milestones": milestones,
        "artifacts": artifacts,
        "updatedAt": datetime.fromtimestamp(transcript_path.stat().st_mtime, tz=timezone.utc).isoformat()
        if transcript_path.exists() else "",
    }


def list_local_conversations(proj: dict, limit: int = 12) -> list[dict]:
    """Pure local 0-cost scan of recent Antigravity conversations under BRAIN_DIR (with real titles if available)."""
    if not BRAIN_DIR.exists():
        return []
    real_titles = fetch_antigravity_conversation_titles()
    candidates = sorted(
        BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[:limit]
    existing_convs = proj.get("conversations") or {}
    out = []
    for p in candidates:
        info = inspect_conversation_transcript(p)
        if info["userTurns"] == 0 or not info["hasUserRequestTag"]:
            continue
        short_id = info["id"]
        full_id = info["fullId"]
        real_t = real_titles.get(full_id) or real_titles.get(short_id) or info["firstPrompt"] or f"Conversation {short_id}"
        out.append({
            "id": short_id,
            "fullId": full_id,
            "title": real_t,
            "userTurns": info["userTurns"],
            "modelSteps": info["modelSteps"],
            "latestContextTokens": info["latestContextTokens"],
            "updatedAt": info["updatedAt"],
            "inMindMap": (short_id in existing_convs) or (full_id in existing_convs),
        })
    return out


def sync_conversation_from_transcript(conv_id: str, title_override: str = "") -> dict:
    """
    Deterministically sync a C1 conversation's real title, turn milestones, and artifacts from transcript.jsonl
    (0 LLM calls). Auto-extracted turn milestones are strictly tagged recordType='turn_observation' and
    status='未验证' (never auto-promoted to verified).
    """
    proj = load_project()
    cid = str(conv_id or "").strip()
    convs = dict(proj.get("conversations") or {})
    if cid not in convs:
        return {"ok": False, "error": f"Conversation not found in mind-map: {cid}", "project": proj}

    tp = _find_transcript_for_conv(cid)
    if tp is None or not tp.exists():
        return {"ok": False, "error": f"No local transcript found for conversation: {cid}", "project": proj}

    info = inspect_conversation_transcript(tp)
    real_titles = fetch_antigravity_conversation_titles()
    discovered_title = (title_override or real_titles.get(info["fullId"]) or real_titles.get(cid) or "").strip()
    if discovered_title:
        convs[cid]["title"] = discovered_title[:50]

    lines = dict(proj.get("lines") or {})
    entries = list(proj.get("entries") or [])
    existing_ids = {e.get("id") for e in entries}
    conv_lines = list(convs[cid].get("lines") or [])

    # Ensure a primary workstream line for synced milestones
    sync_line_key = conv_lines[0] if conv_lines else f"c-{cid[:6]}-1"
    if sync_line_key not in lines:
        lines[sync_line_key] = f"{convs[cid]['title'][:14]} · 推进记录"
    elif "· 主线 1" in str(lines.get(sync_line_key, "")):
        lines[sync_line_key] = f"{convs[cid]['title'][:14]} · 推进记录"
    if sync_line_key not in conv_lines:
        conv_lines.append(sync_line_key)

    added_count = 0
    now_iso = datetime.now(timezone.utc).isoformat()
    # Add up to 10 most recent substantive turn milestones (deduplicated by stable turn ID)
    for ms in info["milestones"][-10:]:
        eid = f"sync-{cid[:8]}-t{ms['turnIndex']}"
        if eid in existing_ids:
            continue
        entries.append({
            "id": eid,
            "line": sync_line_key,
            "recordType": "turn_observation",
            "status": "未验证",
            "verificationStatus": "unverified",
            "provenance": "auto-sync",
            "claim": ms["text"],
            "evidence": f"第 {ms['turnIndex']} 轮 · 自动提取自本地对话日志 ({info['userTurns']}轮/{info['modelSteps']}步)",
            "scope": "",
            "updatedAt": now_iso,
            "history": [],
        })
        existing_ids.add(eid)
        added_count += 1

    # If the conversation has brain markdown artifacts, group them into a dedicated sub-branch
    if info["artifacts"]:
        art_line_key = f"c-{cid[:6]}-docs"
        if art_line_key not in lines:
            lines[art_line_key] = f"{convs[cid]['title'][:12]} · 产出文档"
        if art_line_key not in conv_lines:
            conv_lines.append(art_line_key)
        for idx, fname in enumerate(info["artifacts"], start=1):
            eid = f"sync-{cid[:8]}-doc-{idx}"
            if eid in existing_ids:
                continue
            entries.append({
                "id": eid,
                "line": art_line_key,
                "recordType": "turn_observation",
                "status": "未验证",
                "verificationStatus": "unverified",
                "provenance": "auto-sync",
                "claim": f"文档产出：{fname}",
                "evidence": f"brain/{info['fullId']}/{fname}",
                "scope": "",
                "updatedAt": now_iso,
                "history": [],
            })
            existing_ids.add(eid)
            added_count += 1

    convs[cid]["lines"] = conv_lines
    proj["conversations"] = convs
    proj["lines"] = lines
    proj["entries"] = entries
    saved = save_project(proj, reason=f"sync-conv:{cid}")
    return {
        "ok": True,
        "conversationId": cid,
        "title": convs[cid]["title"],
        "addedEntries": added_count,
        "userTurns": info["userTurns"],
        "modelSteps": info["modelSteps"],
        "latestContextTokens": info["latestContextTokens"],
        "project": saved,
    }


def add_conversation_to_mindmap(conv_id: str, title: str = "", initial_line_label: str = "") -> dict:
    """Attach a local Antigravity conversation as a C1 node in library.json and auto-sync its transcript milestones."""
    proj = load_project()
    cid = re.sub(r"[^A-Za-z0-9_-]", "", str(conv_id or ""))[:16] or f"conv-{int(time.time())}"
    real_titles = fetch_antigravity_conversation_titles()
    resolved_title = str(real_titles.get(cid) or title or f"对话 {cid}").strip()[:50]
    convs = dict(proj.get("conversations") or {})
    lines = dict(proj.get("lines") or {})

    if cid in convs:
        convs[cid]["title"] = resolved_title or convs[cid]["title"]
        line_key = convs[cid]["lines"][0] if convs[cid]["lines"] else None
    else:
        line_key = f"c-{cid[:6]}-1"
        suffix = 1
        while line_key in lines:
            suffix += 1
            line_key = f"c-{cid[:6]}-{suffix}"
        lines[line_key] = str(initial_line_label or f"{resolved_title[:14]} · 推进记录").strip()
        convs[cid] = {
            "id": cid,
            "title": resolved_title,
            "lines": [line_key],
        }

    proj["conversations"] = convs
    proj["lines"] = lines
    saved = save_project(proj, reason=f"add-conv:{cid}")
    # Auto-sync substantive turns & artifacts (0 LLM calls) if local transcript exists
    sync_res = sync_conversation_from_transcript(cid, title_override=resolved_title)
    if sync_res.get("ok"):
        saved = sync_res["project"]
    return {
        "ok": True,
        "conversationId": cid,
        "lineKey": line_key,
        "addedEntries": sync_res.get("addedEntries", 0) if sync_res.get("ok") else 0,
        "project": saved,
    }


def remove_conversation_from_mindmap(conv_id: str) -> dict:
    """Remove a C1 conversation node from library.json (prunes its empty lines; keeps lines with real entries)."""
    proj = load_project()
    cid = str(conv_id or "").strip()
    convs = dict(proj.get("conversations") or {})
    if cid not in convs:
        return {"ok": False, "error": f"Conversation not found: {cid}", "project": proj}
    if len(convs) <= 1:
        return {"ok": False, "error": "Cannot remove the only remaining conversation node", "project": proj}

    removed_lines = list(convs[cid].get("lines") or [])
    del convs[cid]

    lines = dict(proj.get("lines") or {})
    entries = proj.get("entries") or []
    used_lines = {e.get("line") for e in entries}
    fallback_cid = next(iter(convs))
    for lk in removed_lines:
        if lk not in used_lines:
            lines.pop(lk, None)
        else:
            if lk not in convs[fallback_cid]["lines"]:
                convs[fallback_cid]["lines"].append(lk)

    proj["conversations"] = convs
    proj["lines"] = lines
    saved = save_project(proj, reason=f"remove-conv:{cid}")
    return {"ok": True, "removedId": cid, "project": saved}


def rename_conversation(conv_id: str, new_title: str) -> dict:
    proj = load_project()
    cid = str(conv_id or "").strip()
    convs = dict(proj.get("conversations") or {})
    if cid not in convs:
        return {"ok": False, "error": f"Conversation not found: {cid}", "project": proj}
    clean = str(new_title or "").strip()[:50]
    if not clean:
        return {"ok": False, "error": "Title cannot be empty", "project": proj}
    convs[cid]["title"] = clean
    proj["conversations"] = convs
    saved = save_project(proj, reason=f"rename-conv:{cid}")
    return {"ok": True, "conversationId": cid, "title": clean, "project": saved}


def _tokenize_context_vec(text: str) -> list[str]:
    s = (text or "").lower()
    en = re.findall(r"[a-z][a-z0-9_-]{1,20}", s)
    zh_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", s)
    zh_grams: list[str] = []
    for chunk in zh_chunks:
        if len(chunk) <= 4:
            zh_grams.append(chunk)
        for i in range(len(chunk) - 1):
            zh_grams.append(chunk[i : i + 2])
    return en + zh_grams


def _cosine_counter(v1: dict[str, int], v2: dict[str, int]) -> float:
    if not v1 or not v2:
        return 0.0
    common = set(v1.keys()) & set(v2.keys())
    dot = sum(v1[k] * v2[k] for k in common)
    n1 = math.sqrt(sum(v * v for v in v1.values()))
    n2 = math.sqrt(sum(v * v for v in v2.values()))
    return dot / (n1 * n2) if n1 and n2 else 0.0


def _score_context_vector(text: str) -> list[dict]:
    prototypes = [
        ("research", "科研严谨核验", "Research & Verification",
         "数据 实验 验证 对比 自欺 误差 样本 阴性 证据 公知 原创 公式 指标 统计 日志 压缩 留存 评估 分析 复测 严谨 真实 benchmark eval"),
        ("brainstorm", "脑洞跳跃探索", "Creative Leap & Modeling",
         "想法 联想 跳跃 脑图 大脑 意识 习惯 卦象 岔路口 模型 推演 玄学 规律 编码 向量 语境 类人 可能 如果 感觉 探索 未来 idea"),
        ("engineering", "工程工具交付", "Engineering & UI Delivery",
         "插件 代码 bug 修复 更新 界面 侧边栏 右键 改名 删除 同步 按钮 跳转 打开 文件 网页 html github 安装 报错 权限 刷新"),
        ("outreach", "对外传播表达", "Community & Outreach",
         "发帖 文章 知乎 reddit google 社区 评论 回复 英文 标题 截图 推广 浏览 点击 star 展示 简短 自然 好看 流量"),
        ("casual", "轻松日常互动", "Casual & Check-in",
         "哈哈 谢谢 好了 可以 挺好 走吧 不错 温柔 喜欢 酷 累了 休息 聊聊 先这样 懂了 没问题"),
    ]
    q_counts: dict[str, int] = {}
    for tok in _tokenize_context_vec(text):
        q_counts[tok] = q_counts.get(tok, 0) + 1
    out = []
    for key, zh, en, seeds in prototypes:
        p_counts: dict[str, int] = {}
        for tok in _tokenize_context_vec(seeds):
            p_counts[tok] = p_counts.get(tok, 0) + 1
        sc = round(_cosine_counter(q_counts, p_counts), 4)
        out.append({"key": key, "labelZh": zh, "labelEn": en, "score": sc})
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


def read_brain_context_telemetry() -> dict:
    """Pure local 0-LLM-call context vector, local time-of-day rhythm, and implicit voice fingerprint scanner."""
    now_local = datetime.now().astimezone()
    h = now_local.hour
    if 6 <= h < 9:
        slot_zh, slot_en, energy_zh, energy_en, style_zh, style_en = (
            "清晨 (06:00–09:00)", "Early Morning (06–09)", "刚启动", "Warming Up",
            "简洁清晰、先给要点", "Concise, key takeaways first"
        )
    elif 9 <= h < 12:
        slot_zh, slot_en, energy_zh, energy_en, style_zh, style_en = (
            "上午高效 (09:00–12:00)", "Morning Focus (09–12)", "高专注", "Peak Focus",
            "适合深入推演与结构化对比", "Deep analysis & structured comparisons"
        )
    elif 12 <= h < 18:
        slot_zh, slot_en, energy_zh, energy_en, style_zh, style_en = (
            "下午推进 (12:00–18:00)", "Afternoon Flow (12–18)", "中高", "Steady Flow",
            "高效执行、表格直观、少废话", "Action-oriented, tables over prose"
        )
    elif 18 <= h < 23:
        slot_zh, slot_en, energy_zh, energy_en, style_zh, style_en = (
            "晚间创作 (18:00–23:00)", "Evening Creative (18–23)", "灵感活跃", "Creative Peak",
            "鼓励跳跃联想 + 视觉化落地", "Associative leaps + visual prototypes"
        )
    else:
        slot_zh, slot_en, energy_zh, energy_en, style_zh, style_en = (
            "深夜/凌晨 (23:00–06:00)", "Late Night (23–06)", "易疲劳", "Low-Strain",
            "极简省眼、温柔节奏、不堆砌长文", "Ultra-brief, gentle pacing, low cognitive load"
        )

    pos_kws = ["可以", "好了", "对吧", "挺好", "很好", "喜欢", "酷", "走吧", "不错", "太棒"]
    neg_kws = ["别", "不要", "没太懂", "没懂", "不太一样", "麻烦", "有问题", "没了", "删不掉", "打不开", "难看"]
    msgs: list[str] = []
    latest_msg = ""
    latest_mtime = -1.0

    if BRAIN_DIR.exists():
        for p in BRAIN_DIR.glob("*/.system_generated/logs/transcript.jsonl"):
            try:
                mt = p.stat().st_mtime
                last_in_file = ""
                with p.open("r", encoding="utf-8", errors="replace") as f:
                    for ln in f:
                        s = ln.strip()
                        if not s:
                            continue
                        try:
                            rec = json.loads(s)
                        except Exception:
                            continue
                        if rec.get("type") == "USER_INPUT" and rec.get("source") == "USER_EXPLICIT":
                            raw = str(rec.get("content") or "")
                            m = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", raw, re.S)
                            if not m:
                                continue
                            clean = re.sub(r"\s+", " ", m.group(1)).strip()
                            if clean and not clean.startswith("/"):
                                msgs.append(clean)
                                last_in_file = clean
                if last_in_file and mt > latest_mtime:
                    latest_mtime = mt
                    latest_msg = last_in_file
            except Exception:
                continue

    pos_counts: dict[str, int] = {}
    neg_counts: dict[str, int] = {}
    for msg in msgs:
        for kw in pos_kws:
            if kw in msg:
                pos_counts[kw] = pos_counts.get(kw, 0) + 1
        for kw in neg_kws:
            if kw in msg:
                neg_counts[kw] = neg_counts.get(kw, 0) + 1

    top_pos = [{"word": k, "count": v} for k, v in sorted(pos_counts.items(), key=lambda x: x[1], reverse=True)[:6]]
    top_neg = [{"word": k, "count": v} for k, v in sorted(neg_counts.items(), key=lambda x: x[1], reverse=True)[:6]]
    avg_chars = round(sum(len(m) for m in msgs) / len(msgs), 1) if msgs else 0.0
    short_pct = round(sum(1 for m in msgs if len(m) <= 30) / len(msgs) * 100.0, 1) if msgs else 0.0

    profile_path = KB_DIR.parent / "brain-profile" / "brain_profile.md"
    has_profile = profile_path.exists()

    return {
        "localTime": now_local.strftime("%Y-%m-%d %H:%M"),
        "tzName": str(now_local.tzname() or "Local"),
        "hour": h,
        "slotZh": slot_zh,
        "slotEn": slot_en,
        "energyZh": energy_zh,
        "energyEn": energy_en,
        "styleZh": style_zh,
        "styleEn": style_en,
        "latestMessage": latest_msg[:120],
        "contextScores": _score_context_vector(latest_msg),
        "fingerprint": {
            "totalMsgs": len(msgs),
            "avgChars": avg_chars,
            "shortMsgRatioPct": short_pct,
            "topPositive": top_pos,
            "topNegative": top_neg,
        },
        "hasBrainProfile": has_profile,
        "brainProfilePath": str(profile_path) if has_profile else "",
    }


def build_state_payload(query: str = "") -> dict:
    proj = load_project()
    turns = load_turns()
    telemetry = read_live_telemetry()
    conv_id = telemetry.get("conversationId") or "default"
    session_mode = get_session_mode(conv_id)
    cp_text, render_ms = render_checkpoint(proj, query=query, session_id=conv_id, turns=turns)

    counts = {"成立": 0, "边缘": 0, "阴性": 0, "未验证": 0}
    for e in proj["entries"]:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    active_total = len(proj["entries"]) - counts["阴性"]
    progress_pct = round((counts["成立"] / active_total) * 100) if active_total > 0 else 0

    est_cp_tokens = max(1, round(len(cp_text) / 2.2))
    size_ratio_pct = None
    if telemetry["latestContextTokens"] > 0:
        size_ratio_pct = round((est_cp_tokens / telemetry["latestContextTokens"]) * 100.0, 2)

    local_convs = list_local_conversations(proj, 12)
    conv_stats: dict[str, dict] = {}
    for lc in local_convs:
        st_obj = {
            "userTurns": lc["userTurns"],
            "modelSteps": lc["modelSteps"],
            "latestContextTokens": lc["latestContextTokens"],
        }
        conv_stats[lc["id"]] = st_obj
        conv_stats[lc["fullId"]] = st_obj

    return {
        "mode": "live",
        "project": proj,
        "checkpointText": cp_text,
        "libraryPath": str(LIBRARY_PATH),
        "notesPath": str(NOTES_PATH),
        "telemetry": telemetry,
        "sessionMode": session_mode,
        "localConversations": local_convs,
        "convStats": conv_stats,
        "brainContext": read_brain_context_telemetry(),
        "snapshots": list_snapshots(8),
        "archives": read_l3_archives(6),
        "stats": {
            "counts": counts,
            "progressPct": progress_pct,
            "totalLines": len(proj["lines"]),
            "totalEntries": len(proj["entries"]),
            "totalTurns": len(turns),
            "renderMs": render_ms,
            "checkpointChars": len(cp_text),
            "estCheckpointTokens": est_cp_tokens,
            "sizeRatioPct": size_ratio_pct,
            "renderLlmCalls": 0,
        },
    }


TOOLS = [
    {
        "name": "open_mindmap",
        "title": "IIPS 脑图与知识库",
        "description": "Open the interactive IIPS Mind-Map, auditable epistemic ledger, and local telemetry panel.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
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
        "description": "Search ledger facts and session-scoped turn observations using the IIPS inverted index.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query (Chinese or English)."},
                "sessionId": {"type": "string", "description": "Optional session ID filter for turn observations."},
                "limit": {"type": "integer", "description": "Max results (default 5)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "iips_render_checkpoint",
        "title": "渲染 IIPS 检查点",
        "description": "Deterministically render <compacted-summary> from local library.json (0 LLM calls during rendering).",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Optional active topic/question."}
            },
        },
    },
    {
        "name": "iips_consolidate_turn",
        "title": "归档并巩固本轮对话",
        "description": "Fail-closed archive raw turn to L3 JSONL (with secret redaction), record an unverified turn_observation, optionally update facts, and render checkpoint.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "sessionId": {"type": "string"},
                "line": {"type": "string"},
                "userMessage": {"type": "string"},
                "assistantMessage": {"type": "string"},
                "facts": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["userMessage"],
        },
    },
    {
        "name": "app_load_state",
        "title": "Load KB State (App)",
        "description": "App-only tool to fetch the latest library.json state and live telemetry.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {"type": "object", "properties": {"query": {"type": "string"}}},
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_save_project",
        "title": "Save KB Project (App)",
        "description": "App-only tool to persist library.json edits atomically to disk.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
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
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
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
    {
        "name": "app_build_bundle",
        "title": "Build Modular Workstream Bundle (App)",
        "description": "App-only tool to package 1 or more selected L1 workstreams into a deterministic checkpoint prompt for starting/merging/injecting conversations.",
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "string"}},
                "mode": {"type": "string", "enum": ["new", "inject", "copy"]},
                "customGoal": {"type": "string"},
            },
            "required": ["lines"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_spawn_conversation",
        "title": "Spawn New Conversation with Workstream Bundle (App)",
        "description": "App-only fallback tool to create a new Antigravity conversation seeded with selected workstream checkpoints.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "lines": {"type": "array", "items": {"type": "string"}},
                "customGoal": {"type": "string"},
            },
            "required": ["lines"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_rollback_snapshot",
        "title": "Rollback Ledger Snapshot (App)",
        "description": "App-only tool to roll back library.json to a previous automatic snapshot.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {"snapshotId": {"type": "string"}},
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_add_conversation",
        "title": "Add Local Conversation to Mind-Map (App)",
        "description": "App-only tool to attach a local Antigravity conversation as a C1 node with an initial L1 workstream.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {"type": "string"},
                "title": {"type": "string"},
                "initialLineLabel": {"type": "string"},
            },
            "required": ["conversationId"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_remove_conversation",
        "title": "Remove Conversation from Mind-Map (App)",
        "description": "App-only tool to remove an accidentally added C1 conversation node (with automatic rollback snapshot).",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {"conversationId": {"type": "string"}},
            "required": ["conversationId"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_rename_conversation",
        "title": "Rename Conversation Node (App)",
        "description": "App-only tool to rename a C1 conversation node in the mind-map.",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {"type": "string"},
                "title": {"type": "string"},
            },
            "required": ["conversationId", "title"],
        },
        "_meta": {"ui": {"visibility": ["app"]}},
    },
    {
        "name": "app_sync_conversation",
        "title": "Sync Conversation Turns to Mind-Map (App)",
        "description": "App-only tool to deterministically extract new user milestones and artifacts from a local conversation transcript (0 LLM calls, unverified turn_observations).",
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "conversationId": {"type": "string"},
            },
            "required": ["conversationId"],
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
            f"{st['totalEntries']} 条记录，阴性防踩坑 {st['counts']['阴性']} 条，渲染耗时 {st['renderMs']} ms，渲染阶段 0 模型调用）。"
        )
        return {"content": [{"type": "text", "text": summary}], "structuredContent": payload}

    if name == "iips_search":
        proj = load_project()
        turns = load_turns()
        hits = search_entries(
            proj,
            args.get("query", ""),
            limit=int(args.get("limit") or 5),
            session_id=args.get("sessionId"),
            turns=turns,
        )
        return {
            "content": [{"type": "text", "text": json.dumps({"query": args.get("query", ""), "hits": hits}, ensure_ascii=False, indent=2)}],
            "structuredContent": {"hits": hits},
        }

    if name == "iips_render_checkpoint":
        payload = build_state_payload(args.get("query", ""))
        return {"content": [{"type": "text", "text": payload["checkpointText"]}], "structuredContent": payload}

    if name == "iips_consolidate_turn":
        res = consolidate_turn(
            session_id=args.get("sessionId") or "default",
            line=args.get("line") or "default",
            user_message=args.get("userMessage") or "",
            assistant_message=args.get("assistantMessage") or "",
            facts=args.get("facts") or [],
        )
        return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}], "structuredContent": res}

    if name == "app_load_state":
        payload = build_state_payload(args.get("query", ""))
        return {"content": [{"type": "text", "text": "ok"}], "structuredContent": payload}

    if name == "app_save_project":
        saved = save_project(args.get("project", {}))
        payload = build_state_payload("")
        payload["project"] = saved
        return {"content": [{"type": "text", "text": "saved"}], "structuredContent": payload}

    if name == "app_set_session_mode":
        tel = read_live_telemetry()
        cid = args.get("conversationId") or tel.get("conversationId") or "default"
        new_mode = set_session_mode(cid, args.get("mode", "both"))
        payload = build_state_payload("")
        payload["sessionMode"] = new_mode
        return {"content": [{"type": "text", "text": f"mode={new_mode}"}], "structuredContent": payload}

    if name == "app_build_bundle":
        proj = load_project()
        bundle = build_modular_bundle(
            proj,
            line_keys=args.get("lines") or [],
            mode=args.get("mode") or "new",
            custom_goal=args.get("customGoal") or "",
        )
        return {"content": [{"type": "text", "text": bundle["promptText"]}], "structuredContent": bundle}

    if name == "app_spawn_conversation":
        proj = load_project()
        bundle = build_modular_bundle(
            proj,
            line_keys=args.get("lines") or [],
            mode="new",
            custom_goal=args.get("customGoal") or "",
        )
        spawn = spawn_antigravity_conversation(
            title=bundle["title"],
            prompt_text=bundle["promptText"],
            tags=["iips-checkpoint"] + [f"line:{k}" for k in bundle["lines"][:4]],
        )
        return {"content": [{"type": "text", "text": json.dumps({**spawn, "title": bundle["title"]}, ensure_ascii=False)}], "structuredContent": {**spawn, "bundle": bundle}}

    if name == "app_rollback_snapshot":
        rb = rollback_snapshot(args.get("snapshotId"))
        payload = build_state_payload("")
        return {
            "content": [{"type": "text", "text": json.dumps(rb, ensure_ascii=False)}],
            "structuredContent": {**payload, "rollbackResult": rb},
        }

    if name == "app_add_conversation":
        res = add_conversation_to_mindmap(
            conv_id=args.get("conversationId") or "",
            title=args.get("title") or "",
            initial_line_label=args.get("initialLineLabel") or "",
        )
        payload = build_state_payload("")
        return {
            "content": [{"type": "text", "text": json.dumps({"ok": res["ok"], "conversationId": res["conversationId"], "lineKey": res["lineKey"]}, ensure_ascii=False)}],
            "structuredContent": {**payload, "addedConversation": {"id": res["conversationId"], "lineKey": res["lineKey"]}},
        }

    if name == "app_remove_conversation":
        res = remove_conversation_from_mindmap(args.get("conversationId") or "")
        payload = build_state_payload("")
        return {
            "content": [{"type": "text", "text": json.dumps({"ok": res["ok"], "error": res.get("error")}, ensure_ascii=False)}],
            "structuredContent": {**payload, "removeResult": {"ok": res["ok"], "error": res.get("error")}},
        }

    if name == "app_rename_conversation":
        res = rename_conversation(args.get("conversationId") or "", args.get("title") or "")
        payload = build_state_payload("")
        return {
            "content": [{"type": "text", "text": json.dumps({"ok": res["ok"], "error": res.get("error")}, ensure_ascii=False)}],
            "structuredContent": {**payload, "renameResult": {"ok": res["ok"], "error": res.get("error")}},
        }

    if name == "app_sync_conversation":
        res = sync_conversation_from_transcript(args.get("conversationId") or "")
        payload = build_state_payload("")
        return {
            "content": [{"type": "text", "text": json.dumps({"ok": res["ok"], "addedEntries": res.get("addedEntries", 0), "error": res.get("error")}, ensure_ascii=False)}],
            "structuredContent": {**payload, "syncResult": {"ok": res["ok"], "addedEntries": res.get("addedEntries", 0), "error": res.get("error")}},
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
            continue

        try:
            if method == "initialize":
                send({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {"tools": {}, "resources": {}},
                        "serverInfo": {"name": "compaction-checkpoint-app", "version": "0.5.1"},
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
