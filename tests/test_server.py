import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Add src/mcp_app to path for direct unit testing
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "mcp_app"))

import server  # noqa: E402


class TestIIPSServer(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig_kb = server.KB_DIR
        self.orig_lib = server.LIBRARY_PATH
        self.orig_notes = server.NOTES_PATH
        self.orig_modes = server.MODES_PATH
        server.KB_DIR = Path(self.tmp.name)
        server.LIBRARY_PATH = server.KB_DIR / "library.json"
        server.NOTES_PATH = server.KB_DIR / "notes" / "接续笔记.md"
        server.MODES_PATH = server.KB_DIR / "session_modes.json"

    def tearDown(self):
        server.KB_DIR = self.orig_kb
        server.LIBRARY_PATH = self.orig_lib
        server.NOTES_PATH = self.orig_notes
        server.MODES_PATH = self.orig_modes
        self.tmp.cleanup()

    def test_extract_keywords_cn_en(self):
        kws = server.extract_keywords("使用 IIPS 倒排索引防止长对话重复踩坑")
        self.assertIn("iips", kws)
        self.assertTrue(any("倒排" in k or "踩坑" in k for k in kws))

    def test_save_and_load_custom_lines(self):
        proj = {
            "version": 1,
            "lines": {"exp-alpha": "Alpha 实验线"},
            "entries": [
                {"id": "1", "line": "exp-alpha", "status": "verified", "claim": "确定性渲染耗时低于1毫秒"},
                {"id": "2", "line": "exp-alpha", "status": "negative", "claim": "纯向量召回无法阻止重复踩坑"},
            ],
        }
        saved = server.save_project(proj)
        self.assertEqual(saved["entries"][0]["status"], "成立")
        self.assertEqual(saved["entries"][1]["status"], "阴性")

        loaded = server.load_project()
        self.assertIn("exp-alpha", loaded["lines"])
        self.assertEqual(len(loaded["entries"]), 2)

    def test_iips_search_boosts_negative_and_matches(self):
        proj = server.save_project({
            "version": 1,
            "lines": {"core": "核心线"},
            "entries": [
                {"id": "ok1", "line": "core", "status": "成立", "claim": "向量检索需要配合状态分层"},
                {"id": "neg1", "line": "core", "status": "阴性", "claim": "纯向量召回容易把废案召回"},
            ],
        })
        hits = server.search_entries(proj, "向量 召回", limit=5)
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0]["id"], "neg1")

    def test_render_checkpoint_zero_cost(self):
        server.save_project(server.default_project())
        res = server.handle_tool("iips_render_checkpoint", {"query": "脑图"})
        text = res["content"][0]["text"]
        self.assertIn("<compacted-summary", text)
        self.assertIn("已否决 / 勿重复尝试", text)
        self.assertEqual(res["structuredContent"]["stats"]["llmCalls"], 0)

    def test_per_conversation_mode_switch(self):
        self.assertEqual(server.get_session_mode("conv-A"), "both")
        server.set_session_mode("conv-A", "off")
        server.set_session_mode("conv-B", "template")
        self.assertEqual(server.get_session_mode("conv-A"), "off")
        self.assertEqual(server.get_session_mode("conv-B"), "template")
        res = server.handle_tool("app_set_session_mode", {"conversationId": "conv-A", "mode": "both"})
        self.assertEqual(res["structuredContent"]["sessionMode"], "both")


if __name__ == "__main__":
    unittest.main()
