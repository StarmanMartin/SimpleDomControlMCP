import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simpledomcontrol_mcp import checks
from simpledomcontrol_mcp.project import Project
from simpledomcontrol_mcp.server import create_server
from simpledomcontrol_mcp.verification import CheckResult, Finding, Run, VerificationResult

CLEAN = CheckResult(True, 0, [], "")
PASSED = VerificationResult(True, 0, [Run("test-python", "passed", "ok", [], [], []),
                                      Run("test-js", "passed", "ok", [], [], [])], "")


class VerifyTest(unittest.IsolatedAsyncioTestCase):
    async def test_done_when_check_tests_and_renders_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            (root / "library" / "sdc_views.py").write_text("old")
            server = create_server(Project(root, Path("python"), 30))
            (root / "library" / "sdc_views.py").write_text("changed")
            (root / "library" / "book_list.html").write_text("new")
            rendered = {"controllers": [{"tag": "book-list", "status": 200, "html_excerpt": "<ul>",
                                         "server_methods": ["count_books"]}]}
            with (
                patch.object(checks, "check", return_value=CLEAN),
                patch.object(checks, "test", return_value=PASSED) as run_tests,
                patch.object(checks, "_changed_controllers",
                             return_value=[{"tag": "book-list", "url": "/sdc_view/library/book_list"}]) as changed,
                patch.object(checks, "_probe", return_value=rendered) as probe,
            ):
                _, result = await server.call_tool("verify", {})

        run_tests.assert_called_once()
        self.assertEqual(run_tests.call_args.args[1], "all")
        self.assertEqual(changed.call_args.args[1], {"library/sdc_views.py", "library/book_list.html"})
        self.assertEqual(probe.call_args.args[1], "render_many")
        self.assertTrue(result["done"])
        self.assertIn("1 changed controller(s) render", result["verdict"])
        self.assertIn("No asset build is needed", result["build"])
        self.assertEqual(result["controllers"][0]["server_methods"], ["count_books"])

    async def test_not_done_lists_findings_failures_and_broken_renders(self):
        with tempfile.TemporaryDirectory() as temporary:
            server = create_server(Project(Path(temporary).resolve(), Path("python"), 30))
            finding = Finding("error", "library/x.js", 3, "not registered", "add it to the organizer")
            failed = VerificationResult(False, 1, [Run("test-js", "failed", "1 failed", [], [], [])], "")
            with (
                patch.object(checks, "check", return_value=CheckResult(False, 1, [finding], "")),
                patch.object(checks, "test", return_value=failed),
                patch.object(checks, "_changed_controllers", return_value=[{"tag": "x", "url": "/x"}]),
                patch.object(checks, "_probe", return_value={"controllers": [{"tag": "x", "status": 500}]}),
            ):
                _, result = await server.call_tool("verify", {"jest": False})

        self.assertFalse(result["done"])
        self.assertIn("1 sdc_check finding(s)", result["verdict"])
        self.assertIn("failed: test-js", result["verdict"])
        self.assertIn("do not render: x", result["verdict"])
        self.assertEqual(result["next_steps"][-1], "Then call verify again.")


class VerifyEdgeCaseTest(unittest.IsolatedAsyncioTestCase):
    async def _verify(self, tests, rendered, args):
        with tempfile.TemporaryDirectory() as temporary:
            server = create_server(Project(Path(temporary).resolve(), Path("python"), 30))
            with (
                patch.object(checks, "check", return_value=CLEAN),
                patch.object(checks, "test", return_value=tests),
                patch.object(checks, "_changed_controllers", return_value=[{"tag": "x", "url": "/x"}]),
                patch.object(checks, "_probe", return_value={"controllers": rendered}),
            ):
                _, result = await server.call_tool("verify", args)
        return result

    async def test_missing_test_run_is_not_done(self):
        only_python = VerificationResult(False, 1, [Run("test-python", "passed", "ok", [], [], [])], "")
        result = await self._verify(only_python, [{"tag": "x", "status": 200}], {})
        self.assertFalse(result["done"])
        self.assertIn("no result for: test-js", result["verdict"])

    async def test_nonzero_exit_without_failed_run_is_not_done(self):
        crashed = VerificationResult(False, 2, [Run("test-python", "passed", "ok", [], [], [])], "")
        result = await self._verify(crashed, [{"tag": "x", "status": 200}], {"jest": False})
        self.assertFalse(result["done"])
        self.assertIn("exited with 2", result["verdict"])

    async def test_login_required_render_suggests_user(self):
        result = await self._verify(PASSED, [{"tag": "x", "status": 403}], {})
        self.assertFalse(result["done"])
        self.assertTrue(any("Pass user" in step for step in result["next_steps"]))


class ChangedControllersTest(unittest.TestCase):
    def test_parametrized_urls_are_skipped(self):
        overview = {"controllers": [
            {"tag": "book-list", "editable": True, "url": "/sdc_view/library/book_list"},
            {"tag": "book-detail", "editable": True, "url": "/sdc_view/library/book_detail/<int:pk>"}]}
        found = {"controllers": [
            {"tag": "book-list", "view_file": "library/sdc_views.py"},
            {"tag": "book-detail", "view_file": "library/sdc_views.py"}]}
        project = Project(Path.cwd(), Path("python"), 30)
        with (
            patch.object(Project, "manage_json", return_value=overview),
            patch("simpledomcontrol_mcp.discovery.where", return_value=found),
        ):
            result = checks._changed_controllers(project, {"library/sdc_views.py"})
        self.assertEqual(result, [{"tag": "book-list", "url": "/sdc_view/library/book_list"}])
