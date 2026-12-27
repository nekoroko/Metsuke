# tests/test_sandbox_mode.py — METSUKE_SANDBOX=none（VMのみ構成）と SearXNG 検索
#
# 直接実行モードは podman を呼ばないので、ここでは実際にコードを走らせて確かめる。
# Podman 側は引数の組み立てだけを見る（コンテナは起動しない）。

import io
import json
import os
import sys
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from stubs import install_llm_stubs  # noqa: E402

install_llm_stubs()

import sandbox  # noqa: E402
import tools  # noqa: E402


class TestSandboxMode(unittest.TestCase):
    def test_default_is_podman(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("METSUKE_SANDBOX", None)
            self.assertEqual(sandbox.sandbox_mode(), sandbox.MODE_PODMAN)

    def test_only_exact_none_disables(self):
        # 「off」「0」などの曖昧な値では隔離を外さない
        for value in ("off", "0", "false", "", "podman", "nonee"):
            with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": value}):
                self.assertEqual(sandbox.sandbox_mode(), sandbox.MODE_PODMAN, value)
        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": " None "}):
            self.assertEqual(sandbox.sandbox_mode(), sandbox.MODE_NONE)

    def test_podman_mode_still_uses_podman(self):
        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": ""}), \
             mock.patch.object(sandbox, "ensure_sandbox_image",
                               return_value={"ok": True, "built": False, "message": ""}), \
             mock.patch.object(sandbox, "configured_mounts", return_value=[]), \
             mock.patch.object(sandbox.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            sandbox.execute_shell_in_sandbox("echo hi")
            argv = run.call_args[0][0]
            self.assertEqual(argv[:2], ["podman", "run"])
            self.assertIn("none", argv)            # --network none


class TestDirectMode(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"METSUKE_SANDBOX": "none"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_runs_python_without_podman(self):
        with mock.patch.object(sandbox, "_build_podman_args",
                               side_effect=AssertionError("podman を使った")):
            r = sandbox.execute_in_sandbox("print(1 + 1)")
        self.assertTrue(r["success"], r)
        self.assertEqual(r["stdout"].strip(), "2")

    def test_uses_metsuke_python(self):
        # ツール用ライブラリが入っている venv の Python で動くこと
        r = sandbox.execute_in_sandbox("import sys; print(sys.executable)")
        self.assertEqual(r["stdout"].strip(), sys.executable)

    def test_runs_in_workspace(self):
        r = sandbox.execute_shell_in_sandbox("pwd")
        self.assertEqual(os.path.realpath(r["stdout"].strip()),
                         os.path.realpath(sandbox.WORKSPACE))

    def test_host_env_is_not_inherited(self):
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "sk-should-not-leak"}):
            r = sandbox.execute_in_sandbox(
                "import os; print(os.environ.get('OPENAI_API_KEY', 'absent'))")
        self.assertEqual(r["stdout"].strip(), "absent")

    def test_explicit_env_is_passed(self):
        r = sandbox.execute_in_sandbox(
            "import os; print(os.environ['TAVILY_API_KEY'])",
            env={"TAVILY_API_KEY": "tvly-x"})
        self.assertEqual(r["stdout"].strip(), "tvly-x")

    def test_timeout(self):
        r = sandbox.execute_in_sandbox("import time; time.sleep(5)", timeout=1)
        self.assertFalse(r["success"])
        self.assertIn("タイムアウト", r["stderr"])

    def test_image_status_and_ensure(self):
        st = sandbox.image_status()
        self.assertEqual(st["state"], "direct")
        self.assertIn("warning", st)
        with mock.patch.object(sandbox.subprocess, "run",
                               side_effect=AssertionError("podman build を呼んだ")):
            self.assertTrue(sandbox.ensure_sandbox_image()["ok"])


class TestHostWorkspace(unittest.TestCase):
    """METSUKE_WORKSPACE: ホスト側の作業ディレクトリだけを変え、コンテナ内のパスは変えない"""

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        patcher = mock.patch.object(sandbox, "HOST_WORKSPACE", self.dir)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_podman_mounts_host_dir_at_container_path(self):
        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": ""}), \
             mock.patch.object(sandbox, "configured_mounts", return_value=[]):
            argv = sandbox._build_podman_args(["true"], network=False,
                                              writable_workspace=False, env={}, extra_mounts=[])
        self.assertIn(f"{self.dir}:{sandbox.WORKSPACE}:ro", argv)

    def test_symlinked_host_paths_are_resolved(self):
        # macOS の /tmp → /private/tmp と同じ形。VM には実パスしか共有されない
        link = self.dir + "-link"
        os.symlink(self.dir, link)
        self.addCleanup(os.unlink, link)
        extra = os.path.join(self.dir, "data")
        os.makedirs(extra)
        with mock.patch.object(sandbox, "HOST_WORKSPACE", link), \
             mock.patch.dict(os.environ, {"METSUKE_SANDBOX": ""}), \
             mock.patch.object(sandbox, "configured_mounts",
                               return_value=[(os.path.join(link, "data"), "/data", "ro")]):
            argv = sandbox._build_podman_args(["true"], network=False,
                                              writable_workspace=True, env={}, extra_mounts=[])
        real = os.path.realpath(self.dir)
        self.assertIn(f"{real}:{sandbox.WORKSPACE}:rw", argv)
        self.assertIn(f"{os.path.join(real, 'data')}:/data:ro", argv)
        self.assertFalse(any(a.startswith(link) for a in argv))

    def test_code_file_is_written_to_host_dir(self):
        seen = {}

        def fake_run(argv, timeout, **kw):
            seen["argv"] = argv
            seen["files"] = os.listdir(self.dir)
            return {"success": True, "stdout": "", "stderr": ""}

        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": ""}), \
             mock.patch.object(sandbox, "_run_in_container", side_effect=fake_run):
            sandbox.execute_in_sandbox("print(1)")
        self.assertEqual(len(seen["files"]), 1)
        # コンテナ内からはコンテナ側のパスで呼ぶ
        self.assertTrue(seen["argv"][1].startswith(sandbox.WORKSPACE + "/"))

    def test_direct_mode_runs_in_host_dir(self):
        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": "none"}):
            r = sandbox.execute_in_sandbox("import os; print(os.getcwd())")
        self.assertTrue(r["success"], r)
        self.assertEqual(os.path.realpath(r["stdout"].strip()), os.path.realpath(self.dir))

    def test_output_is_read_as_utf8_regardless_of_locale(self):
        # 日本語版 Windows の既定は cp932 で、コンテナの UTF-8 出力を読めない
        done = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.dict(os.environ, {"METSUKE_SANDBOX": ""}), \
             mock.patch.object(sandbox, "ensure_sandbox_image", return_value={"ok": True}), \
             mock.patch.object(sandbox, "configured_mounts", return_value=[]), \
             mock.patch.object(sandbox.subprocess, "run", return_value=done) as run:
            sandbox.execute_in_sandbox("print(1)")
        self.assertEqual(run.call_args.kwargs["encoding"], "utf-8")

    def test_extra_mount_accepts_windows_drive(self):
        got = sandbox.parse_mounts("C:\\data\\logs:/data:rw\nD:/in:/in\n/var/log:/logs:ro")
        self.assertEqual(got, [("C:\\data\\logs", "/data", "rw"),
                               ("D:/in", "/in", "ro"),
                               ("/var/log", "/logs", "ro")])


def _response(payload: dict):
    body = io.BytesIO(json.dumps(payload).encode("utf-8"))
    cm = mock.MagicMock()
    cm.__enter__.return_value = body
    return cm


class TestSearxng(unittest.TestCase):
    def test_formats_results(self):
        payload = {"results": [
            {"title": "A", "url": "https://a.example", "content": "aaa"},
            {"title": "B", "url": "https://b.example", "content": "bbb"},
        ]}
        with mock.patch.object(tools.urllib.request, "urlopen",
                               return_value=_response(payload)) as op:
            out = tools._search_searxng("テスト", "http://localhost:8888/")
        url = op.call_args[0][0].full_url
        self.assertTrue(url.startswith("http://localhost:8888/search?"))
        self.assertIn("format=json", url)
        self.assertIn("タイトル: A", out)
        self.assertIn("URL: https://b.example", out)

    def test_403_explains_json_format(self):
        err = urllib.error.HTTPError("http://x/search", 403, "Forbidden", {}, None)
        with mock.patch.object(tools.urllib.request, "urlopen", side_effect=err):
            out = tools._search_searxng("q", "http://x")
        self.assertIn("json", out)

    def test_web_search_routes_to_searxng(self):
        settings = {"search_provider": "searxng", "searxng_url": "http://x"}
        with mock.patch.object(tools, "_read_settings", return_value=settings), \
             mock.patch.object(tools, "_search_searxng", return_value="ok") as s:
            self.assertEqual(tools.web_search("q"), "ok")
        s.assert_called_once_with("q", "http://x")

    def test_web_search_falls_back_without_url(self):
        settings = {"search_provider": "searxng", "searxng_url": ""}
        with mock.patch.object(tools, "_read_settings", return_value=settings), \
             mock.patch.object(tools, "_search_duckduckgo", return_value="ddg") as d:
            self.assertEqual(tools.web_search("q"), "ddg")
        d.assert_called_once()


if __name__ == "__main__":
    unittest.main()
