import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp.exceptions import ToolError

from simpledomcontrol_mcp.project import CommandResult, Project, ProjectTimeoutError
from simpledomcontrol_mcp.server import create_server


class VerificationContractTest(unittest.IsolatedAsyncioTestCase):
    async def test_check_keeps_findings_on_nonzero_exit_with_startup_warnings(self):
        root = Path.cwd()
        finding = {
            "severity": "error",
            "file": str(root / "catalog/controller.js"),
            "line": 7,
            "message": "contentUrl does not match the view URL",
            "fix": 'set this.contentUrl = "/sdc_view/catalog/reviews"',
        }
        result = CommandResult(1, f"[SDC] startup warning\n{json.dumps([finding], indent=1)}", "stderr warning")
        server = create_server(Project(root, Path("python"), 30))
        with patch.object(Project, "manage", return_value=result) as manage:
            _, report = await server.call_tool("sdc_check", {"strict": True})

        manage.assert_called_once_with("sdc_agent", "check", "--json", "--strict")
        self.assertFalse(report["ok"])
        self.assertEqual(report["exit_code"], 1)
        self.assertEqual(report["findings"], [{**finding, "file": "catalog/controller.js"}])
        self.assertEqual(report["diagnostics"], "[SDC] startup warning\nstderr warning")

    async def test_all_tests_reports_missing_node_modules_as_skipped(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        output = "test-python: ok  Ran 1 test OK\ntest-js: not run: no node_modules (run `yarn install`)"
        with patch.object(Project, "manage", return_value=CommandResult(0, output, "")) as manage:
            _, report = await server.call_tool("sdc_test", {"mode": "all"})

        manage.assert_called_once_with("sdc_agent", "test", "--all")
        self.assertFalse(report["ok"])
        self.assertEqual(report["exit_code"], 0)
        self.assertEqual([run["status"] for run in report["runs"]], ["passed", "skipped"])
        self.assertIn("yarn install", report["runs"][1]["next_steps"][0])

    async def test_jest_identifies_busy_port_and_project_logs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            main_log = root / ".sdc_agent/logs/test-js.log"
            server_log = root / "Assets/tests/logs/jest_server.log"
            main_log.parent.mkdir(parents=True)
            server_log.parent.mkdir(parents=True)
            main_log.write_text("Starting server on port 8765 (log: ./Assets/tests/logs/jest_server.log)\n")
            server_log.write_text("Error: That port is already in use.\n")
            output = f"test-js: FAILED  Jest setup failed\n  full log: {main_log}"
            server = create_server(Project(root, Path("python"), 30))
            with patch.object(Project, "manage", return_value=CommandResult(1, output, "")) as manage:
                _, report = await server.call_tool("sdc_test", {"mode": "jest", "targets": ["catalog.test.js"]})

        manage.assert_called_once_with("sdc_agent", "test", "--js", "catalog.test.js")
        run = report["runs"][0]
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["logs"], [".sdc_agent/logs/test-js.log", "Assets/tests/logs/jest_server.log"])
        self.assertIn("8765", run["next_steps"][0])
        self.assertIn("port is already in use", run["details"][0])

    async def test_timeout_and_unavailable_command_have_actionable_tool_errors(self):
        server = create_server(Project(Path.cwd(), Path("python"), 1))
        with patch.object(Project, "manage", side_effect=ProjectTimeoutError("sdc_agent build timed out.")):
            with self.assertRaisesRegex(ToolError, "timed out.*--timeout"):
                await server.call_tool("sdc_build", {})

        unavailable = CommandResult(1, "", "Unknown command: 'sdc_agent'")
        with patch.object(Project, "manage", return_value=unavailable):
            with self.assertRaisesRegex(ToolError, "does not provide sdc_agent"):
                await server.call_tool("sdc_check", {})

    async def test_jest_timeout_mentions_the_test_server(self):
        server = create_server(Project(Path.cwd(), Path("python"), 1))
        with patch.object(Project, "manage", side_effect=ProjectTimeoutError("sdc_agent test timed out.")):
            with self.assertRaisesRegex(ToolError, "test server may still be running"):
                await server.call_tool("sdc_test", {"mode": "jest"})
