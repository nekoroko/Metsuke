# tests/test_agent_scope.py — エージェントが触れる範囲（作業ディレクトリ・Web）
#
# read_file などはコンテナの外で動くので、実際にファイルを置いて確かめる。

import os
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stubs import install_llm_stubs  # noqa: E402

install_llm_stubs()

import graph  # noqa: E402
import graphs  # noqa: E402
import settings_store  # noqa: E402
import tools  # noqa: E402


class TestWorkspaceOnly(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.join(tmp.name, "work")
        self.sibling = os.path.join(tmp.name, "work-secret")   # 名前の前方一致で通らないこと
        os.makedirs(self.root)
        os.makedirs(self.sibling)
        self.secret = os.path.join(self.sibling, "secret.txt")
        with open(self.secret, "w", encoding="utf-8") as f:
            f.write("SECRET")
        patcher = mock.patch.object(tools, "HOST_WORKSPACE", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_inside_works_by_relative_and_container_path(self):
        self.assertIn("書き込み成功", tools.write_file("sub/a.txt|hello|world"))
        self.assertEqual(tools.read_file("sub/a.txt"), "hello|world")
        self.assertEqual(tools.read_file("/tmp/agent_workspace/sub/a.txt"), "hello|world")
        self.assertIn("[DIR] sub", tools.list_directory())
        self.assertIn("a.txt", tools.list_directory("/tmp/agent_workspace/sub"))
        self.assertIn("[DIR] sub/", tools.build_workspace_context())

    def test_outside_is_refused(self):
        os.symlink(self.secret, os.path.join(self.root, "link.txt"))
        os.symlink(self.sibling, os.path.join(self.root, "linkdir"))
        for path in (self.secret, "../work-secret/secret.txt", "link.txt",
                     "linkdir/secret.txt",
                     "/tmp/agent_workspace/../work-secret/secret.txt"):
            with self.subTest(path=path):
                self.assertIn("外にはアクセスできません", tools.read_file(path))
                self.assertIn("外にはアクセスできません", tools.write_file(f"{path}|x"))
        self.assertIn("外にはアクセスできません", tools.list_directory(self.sibling))
        self.assertIn("外にはアクセスできません", tools.list_directory("linkdir"))
        with open(self.secret, encoding="utf-8") as f:
            self.assertEqual(f.read(), "SECRET")

    def test_broken_link_does_not_break_listing(self):
        os.symlink("/nonexistent", os.path.join(self.root, "broken"))
        self.assertIn("broken", tools.list_directory())
        self.assertIn("broken", tools.build_workspace_context())

    def test_fetch_url_does_not_open_local_files(self):
        with mock.patch("urllib.request.urlopen") as opened:
            for url in (f"file://{self.secret}", f"FILE://{self.secret}",
                        f"<URL:file://{self.secret}>", "ftp://example.com/x"):
                self.assertIn("http://", tools.fetch_url(url))
            opened.assert_not_called()


class TestWebOff(unittest.TestCase):
    def _db(self, provider):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "s.db")
        conn = sqlite3.connect(path)
        conn.execute("CREATE TABLE settings (key TEXT, value TEXT)")
        conn.execute("INSERT INTO settings VALUES ('search_provider', ?)", (provider,))
        conn.commit()
        conn.close()
        patcher = mock.patch.object(settings_store, "DB_PATH", path)
        patcher.start()
        self.addCleanup(patcher.stop)
        return path

    def test_nothing_goes_out(self):
        self._db("off")
        with mock.patch("urllib.request.urlopen") as opened, \
                mock.patch.object(tools, "_search_duckduckgo") as ddg:
            for result in (tools.web_search("x"), tools.suggest_keywords("x"),
                           tools.fetch_url("https://example.com")):
                self.assertEqual(result, tools.WEB_DISABLED)
            opened.assert_not_called()
            ddg.assert_not_called()

    def test_prompt_does_not_offer_web_tools(self):
        self._db("off")
        for step in (0, 9):
            prompt = graph.build_system_prompt(step_count=step, max_steps=10)
            self.assertIn("Web検索は使えません", prompt)
            for name in tools.WEB_TOOLS:
                self.assertNotIn(name, prompt)

    def test_research_graph_is_replaced(self):
        self._db("off")
        self.assertEqual(graphs.resolve_kind(override=graphs.RESEARCH), graphs.REACT)

    def test_on_by_default(self):
        self._db("duckduckgo")
        self.assertTrue(settings_store.web_access_enabled())
        self.assertEqual(graphs.resolve_kind(override=graphs.RESEARCH), graphs.RESEARCH)
        self.assertIn("web_search(query)", graph.build_system_prompt())

    def test_unreadable_db_stops_web(self):
        path = self._db("off")
        with open(path, "wb") as f:
            f.write(b"not a database" * 100)
        self.assertFalse(settings_store.web_access_enabled())


if __name__ == "__main__":
    unittest.main()
