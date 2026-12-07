import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simpledomcontrol_mcp.project import CommandResult, Project, ProjectError
from simpledomcontrol_mcp.server import create_server


class WorkflowContractTest(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_reports_partial_scaffold(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            app = root / "library"
            app.mkdir()

            def interrupted(*args):
                (app / "models.py").write_text("class BookReview: ...\n")
                raise ProjectError("manage.py sdc_agent timed out.")

            server = create_server(Project(root, Path("python"), 30))
            with (
                patch.object(Project, "manage_json", return_value={"models": []}),
                patch.object(Project, "manage", side_effect=interrupted) as manage,
            ):
                _, result = await server.call_tool("new_model", {"app": "library", "name": "BookReview"})

        manage.assert_called_once_with("sdc_agent", "new-model", "library", "BookReview")
        self.assertFalse(result["ok"])
        self.assertIn("timed out", result["error"])
        self.assertEqual(result["files"]["created"], ["library/models.py"])

    async def test_migrations_use_explicit_alias_and_noninteractive_flags(self):
        with tempfile.TemporaryDirectory() as temporary:
            server = create_server(Project(Path(temporary).resolve(), Path("python"), 30))
            with patch.object(Project, "manage", return_value=CommandResult(0, "", "")) as manage:
                tool = next(tool for tool in await server.list_tools() if tool.name == "migrations_apply")
                self.assertIn("database", tool.inputSchema["required"])

                _, result = await server.call_tool("migrations_apply", {"database": "staging-db", "app": "library"})

        manage.assert_called_once_with("migrate", "--noinput", "--database=staging-db", "library")
        self.assertTrue(result["ok"])
        self.assertEqual(result["database"], "staging-db")
