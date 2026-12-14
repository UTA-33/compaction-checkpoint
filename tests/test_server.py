import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "mcp_app"))

import server  # noqa: E402


class TestIIPSServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig = (
            server.KB_DIR,
            server.LIBRARY_PATH,
            server.NOTES_PATH,
            server.MODES_PATH,
            server.TURNS_PATH,
            server.SNAPSHOT_DIR,
            server.ARCHIVE_DIR,
        )
        server.KB_DIR = Path(self.tmp.name)
        server.LIBRARY_PATH = server.KB_DIR / "library.json"
        server.NOTES_PATH = server.KB_DIR / "notes" / "接续笔记.md"
        server.MODES_PATH = server.KB_DIR / "session_modes.json"
        server.TURNS_PATH = server.KB_DIR / ".checkpoints" / "turns.json"
        server.SNAPSHOT_DIR = server.KB_DIR / ".checkpoints" / "snapshots"
        server.ARCHIVE_DIR = server.KB_DIR / "archive" / "checkpoints"

    def tearDown(self):
        (
            server.KB_DIR,
            server.LIBRARY_PATH,
            server.NOTES_PATH,
            server.MODES_PATH,
            server.TURNS_PATH,
            server.SNAPSHOT_DIR,
            server.ARCHIVE_DIR,
        ) = self.orig
        self.tmp.cleanup()

    def test_extract_keywords_cn_en(self):
        kws = server.extract_keywords("使用 IIPS 倒排索引防止长对话重复踩坑")
        self.assertIn("iips", kws)
        self.assertTrue(any("倒排" in k or "踩坑" in k for k in kws))

    def test_save_and_load_custom_lines_and_history(self):
        proj = {
            "version": 2,
            "lines": {"exp-alpha": "Alpha 实验线"},
            "entries": [
                {"id": "1", "line": "exp-alpha", "status": "verified", "claim": "确定性渲染耗时低于1毫秒", "evidence": "v1"},
                {"id": "2", "line": "exp-alpha", "status": "negative", "claim": "纯向量召回无法阻止重复踩坑", "scope": "无状态过滤时"},
            ],
        }
        saved = server.save_project(proj)
        self.assertEqual(saved["entries"][0]["status"], "成立")
        self.assertEqual(saved["entries"][0]["verificationStatus"], "verified")
        self.assertEqual(saved["entries"][1]["status"], "阴性")

        # Updating status preserves history instead of silently discarding prior evidence
        saved["entries"][0]["status"] = "边缘"
        saved["entries"][0]["evidence"] = "v2"
        updated = server.save_project(saved)
        self.assertEqual(len(updated["entries"][0]["history"]), 1)
        self.assertEqual(updated["entries"][0]["history"][0]["prevStatus"], "成立")
        self.assertEqual(updated["entries"][0]["history"][0]["prevEvidence"], "v1")

    def test_corrupted_json_refuses_silent_overwrite(self):
        server.LIBRARY_PATH.write_text("{ broken json !!!", encoding="utf-8")
        with self.assertRaises(server.CorruptedStoreError):
            server.load_project()
        with self.assertRaises(server.CorruptedStoreError):
            server.save_project(server.default_project())
        # Original corrupted content remains untouched for user recovery
        self.assertEqual(server.LIBRARY_PATH.read_text(encoding="utf-8"), "{ broken json !!!")

    def test_path_boundary_guard_blocks_escape(self):
        outside = Path(self.tmp.name).parent / "escaped_file.json"
        with self.assertRaises(server.PathBoundaryError):
            server.atomic_write_text(outside, "bad", allowed_root=server.KB_DIR)

    def test_consolidate_turn_defaults_unverified_redacts_secrets_and_isolates_sessions(self):
        res_a = server.consolidate_turn(
            session_id="sess-A",
            line="core",
            user_message="测试 token sk-1234567890abcdef12345678 与会话隔离",
            assistant_message="普通回复不应自动标记为已验证事实 Bearer secret_token_1234567890",
        )
        self.assertTrue(res_a["ok"])
        self.assertEqual(res_a["recordType"], "turn_observation")
        self.assertEqual(res_a["verificationStatus"], "unverified")

        archived_text = Path(res_a["archiveFile"]).read_text(encoding="utf-8")
        self.assertNotIn("sk-1234567890abcdef12345678", archived_text)
        self.assertNotIn("secret_token_1234567890", archived_text)
        self.assertIn("[REDACTED_API_KEY]", archived_text)
        self.assertIn("[REDACTED_TOKEN]", archived_text)

        # Session B search should NOT see Session A's turn observations
        proj = server.load_project()
        turns = server.load_turns()
        hits_a = server.search_entries(proj, "会话隔离", session_id="sess-A", turns=turns)
        hits_b = server.search_entries(proj, "会话隔离", session_id="sess-B", turns=turns)
        self.assertTrue(any(h["id"] == res_a["turnId"] for h in hits_a))
        self.assertFalse(any(h["id"] == res_a["turnId"] for h in hits_b))

    def test_iips_search_boosts_negative_and_matches(self):
        proj = server.save_project({
            "version": 2,
            "lines": {"core": "核心线"},
            "entries": [
                {"id": "ok1", "line": "core", "status": "成立", "claim": "向量检索需要配合状态分层"},
                {"id": "neg1", "line": "core", "status": "阴性", "claim": "纯向量召回容易把废案召回"},
            ],
        })
        hits = server.search_entries(proj, "向量 召回", limit=5)
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "neg1")

    def test_render_checkpoint_zero_cost_and_size_guard(self):
        server.save_project(server.default_project())
        res = server.handle_tool("iips_render_checkpoint", {"query": "向量"})
        text = res["content"][0]["text"]
        self.assertIn("<compacted-summary", text)
        self.assertIn("已否决 / 勿重复尝试", text)
        self.assertEqual(res["structuredContent"]["stats"]["renderLlmCalls"], 0)
        self.assertTrue(server.checkpoint_fits("short", [{"role": "user", "content": "x" * 1000}], 0.22))
        self.assertFalse(server.checkpoint_fits("x" * 300, [{"role": "user", "content": "x" * 1000}], 0.22))

    def test_per_conversation_mode_switch(self):
        self.assertEqual(server.get_session_mode("conv-A"), "both")
        server.set_session_mode("conv-A", "off")
        server.set_session_mode("conv-B", "template")
        self.assertEqual(server.get_session_mode("conv-A"), "off")
        self.assertEqual(server.get_session_mode("conv-B"), "template")
        res = server.handle_tool("app_set_session_mode", {"conversationId": "conv-A", "mode": "both"})
        self.assertEqual(res["structuredContent"]["sessionMode"], "both")

    def test_modular_multi_line_merge_bundle(self):
        server.save_project({
            "version": 2,
            "lines": {"core": "核心", "ui": "脑图", "other": "其他"},
            "entries": [
                {"id": "1", "line": "core", "status": "成立", "claim": "核心结论A"},
                {"id": "2", "line": "ui", "status": "阴性", "claim": "不要用硬编码耗时下限", "scope": "所有演示页"},
                {"id": "3", "line": "other", "status": "成立", "claim": "不应被选中的其他主线"},
            ],
        })
        res = server.handle_tool("app_build_bundle", {"lines": ["core", "ui"], "customGoal": "合并开发第二期"})
        bundle = res["structuredContent"]
        self.assertEqual(bundle["lines"], ["core", "ui"])
        self.assertIn("核心结论A", bundle["promptText"])
        self.assertIn("不要用硬编码耗时下限", bundle["promptText"])
        self.assertIn("合并开发第二期", bundle["promptText"])
        self.assertNotIn("不应被选中的其他主线", bundle["promptText"])

    def test_automatic_snapshot_and_rollback(self):
        v1 = server.save_project({
            "version": 2,
            "lines": {"core": "核心"},
            "entries": [{"id": "e1", "line": "core", "status": "成立", "claim": "原始正确结论"}],
        })
        self.assertEqual(len(v1["entries"]), 1)

        # Mutate (mistakenly delete e1) -> automatic snapshot of v1 is saved before overwrite
        v2 = server.save_project({"version": 2, "lines": {"core": "核心"}, "entries": []})
        self.assertEqual(len(v2["entries"]), 0)
        snaps = server.list_snapshots()
        self.assertGreaterEqual(len(snaps), 1)

        # Roll back to latest snapshot -> e1 is restored!
        rb = server.handle_tool("app_rollback_snapshot", {})
        self.assertTrue(rb["structuredContent"]["rollbackResult"]["ok"])
        restored = server.load_project()
        self.assertEqual(len(restored["entries"]), 1)
        self.assertEqual(restored["entries"][0]["claim"], "原始正确结论")

    def test_read_l3_archives_preview(self):
        server.consolidate_turn(
            session_id="arch-1",
            line="core",
            user_message="归档预览测试 sk-1234567890abcdef12345678",
            assistant_message="完成归档",
        )
        archs = server.read_l3_archives(limit=5)
        self.assertGreaterEqual(len(archs), 1)
        joined = " ".join(archs[0]["preview"])
        self.assertIn("[REDACTED_API_KEY]", joined)
        self.assertNotIn("sk-1234567890abcdef12345678", joined)

    def test_add_conversation_creates_c1_node_and_initial_l1_line(self):
        server.save_project(server.default_project())
        res = server.handle_tool("app_add_conversation", {
            "conversationId": "conv9988",
            "title": "配置 cua-driver 新对话",
        })
        added = res["structuredContent"]["addedConversation"]
        self.assertEqual(added["id"], "conv9988")
        proj = server.load_project()
        self.assertIn("conv9988", proj["conversations"])
        self.assertIn(added["lineKey"], proj["lines"])
        self.assertIn(added["lineKey"], proj["conversations"]["conv9988"]["lines"])

        # Rename & remove conversation cleanly
        ren = server.handle_tool("app_rename_conversation", {"conversationId": "conv9988", "title": "重命名后的对话"})
        self.assertTrue(ren["structuredContent"]["renameResult"]["ok"])
        self.assertEqual(server.load_project()["conversations"]["conv9988"]["title"], "重命名后的对话")

        rem = server.handle_tool("app_remove_conversation", {"conversationId": "conv9988"})
        self.assertTrue(rem["structuredContent"]["removeResult"]["ok"])
        proj_after = server.load_project()
        self.assertNotIn("conv9988", proj_after["conversations"])
        self.assertNotIn(added["lineKey"], proj_after["lines"])

    def test_all_tools_declare_four_boolean_mcp_annotations(self):
        required_hints = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
        self.assertGreaterEqual(len(server.TOOLS), 14)
        for tool in server.TOOLS:
            ann = tool.get("annotations")
            self.assertIsInstance(ann, dict, f"Tool {tool['name']} missing annotations")
            for hint in required_hints:
                self.assertIn(hint, ann, f"Tool {tool['name']} missing {hint}")
                self.assertIsInstance(ann[hint], bool, f"Tool {tool['name']}.{hint} must be bool")

    def test_provenance_distinction_surfaced_in_rendered_checkpoint(self):
        server.save_project({
            "lines": {"exp": "实验主线"},
            "entries": [
                {"id": "h1", "line": "exp", "status": "阴性", "provenance": "human_review", "claim": "人类否决的高风险方案"},
                {"id": "a1", "line": "exp", "status": "边缘", "provenance": "agent", "claim": "模型提议的待确认假设"},
            ],
        })
        cp, _ = server.render_checkpoint(server.load_project(), query="方案 假设")
        self.assertIn("[human]", cp)
        self.assertIn("[agent]", cp)

    def test_full_mcp_tool_handler_coverage(self):
        # Explicitly exercise every declared MCP tool by name for 100% tool test coverage
        r_open = server.handle_tool("open_mindmap", {"query": ""})
        self.assertIn("structuredContent", r_open)

        r_load = server.handle_tool("app_load_state", {"query": ""})
        self.assertIn("project", r_load["structuredContent"])

        r_save = server.handle_tool("app_save_project", {
            "project": {"lines": {"l1": "主线 1"}, "entries": [{"id": "t1", "line": "l1", "status": "成立", "claim": "基准测试通过"}]}
        })
        self.assertIn("project", r_save["structuredContent"])

        r_search = server.handle_tool("iips_search", {"query": "基准测试"})
        self.assertTrue(len(r_search["structuredContent"]["hits"]) >= 1)

        r_render = server.handle_tool("iips_render_checkpoint", {"query": "基准测试"})
        self.assertIn("<compacted-summary", r_render["content"][0]["text"])

        r_cons = server.handle_tool("iips_consolidate_turn", {"sessionId": "cov1", "line": "l1", "userMessage": "测试巩固工具"})
        self.assertIn("archiveFile", r_cons["structuredContent"])

        r_mode = server.handle_tool("app_set_session_mode", {"conversationId": "cov1", "mode": "both"})
        self.assertEqual(r_mode["structuredContent"]["sessionMode"], "both")

        r_bundle = server.handle_tool("app_build_bundle", {"lines": ["l1"], "mode": "new"})
        self.assertIn("<compacted-summary", r_bundle["structuredContent"]["promptText"])

        orig_ls = server.os.environ.pop("ANTIGRAVITY_LS_ADDRESS", None)
        try:
            r_spawn = server.handle_tool("app_spawn_conversation", {"lines": ["l1"]})
        finally:
            if orig_ls is not None:
                server.os.environ["ANTIGRAVITY_LS_ADDRESS"] = orig_ls
        self.assertIn("bundle", r_spawn["structuredContent"])

        r_rb = server.handle_tool("app_rollback_snapshot", {})
        self.assertIn("rollbackResult", r_rb["structuredContent"])

        r_add = server.handle_tool("app_add_conversation", {"conversationId": "cov_sync", "title": "测试同步"})
        self.assertEqual(r_add["structuredContent"]["addedConversation"]["id"], "cov_sync")

        r_sync = server.handle_tool("app_sync_conversation", {"conversationId": "cov_sync"})
        self.assertIn("syncResult", r_sync["structuredContent"])

        r_ren = server.handle_tool("app_rename_conversation", {"conversationId": "cov_sync", "title": "新名字"})
        self.assertTrue(r_ren["structuredContent"]["renameResult"]["ok"])

        r_rem = server.handle_tool("app_remove_conversation", {"conversationId": "cov_sync"})
        self.assertTrue(r_rem["structuredContent"]["removeResult"]["ok"])


if __name__ == "__main__":
    unittest.main()
