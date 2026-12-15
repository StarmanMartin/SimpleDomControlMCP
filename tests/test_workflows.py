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

    async def test_new_model_passes_fields_and_access(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            server = create_server(Project(root, Path("python"), 30))
            with (
                patch.object(Project, "manage_json", return_value={"models": []}),
                patch.object(Project, "manage", return_value=CommandResult(0, "", "")) as manage,
                patch("simpledomcontrol_mcp.workflows._with_guidance", side_effect=lambda p, r, t, i: r),
            ):
                _, result = await server.call_tool("new_model", {
                    "app": "library", "name": "Review", "fields": ["book:fk:Book", "comment:text?"],
                    "access": "all"})
                with self.assertRaisesRegex(Exception, "name:type"):
                    await server.call_tool("new_model", {"app": "library", "name": "Review",
                                                         "fields": ["rating int"]})

        manage.assert_called_once_with("sdc_agent", "new-model", "library", "Review", "--field", "book:fk:Book",
                                       "--field", "comment:text?", "--access", "all")
        self.assertTrue(result["ok"])
        self.assertIn("fields and access rule are generated", result["next_steps"][0])

    async def test_old_sdc_without_field_support_gets_a_hint(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            server = create_server(Project(root, Path("python"), 30))
            failed = CommandResult(2, "", "manage.py sdc_agent: error: unrecognized arguments: --field a:int")
            with (
                patch.object(Project, "manage_json", return_value={"models": []}),
                patch.object(Project, "manage", return_value=failed),
                patch("simpledomcontrol_mcp.workflows._with_guidance", side_effect=lambda p, r, t, i: r),
            ):
                _, result = await server.call_tool("new_model", {"app": "library", "name": "Review",
                                                                 "fields": ["a:int"]})

        self.assertFalse(result["ok"])
        self.assertIn("predates fields and access", " ".join(result["next_steps"]))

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


class GuidanceInResultsTest(unittest.IsolatedAsyncioTestCase):
    async def test_new_controller_attaches_guidance_and_points_at_the_generated_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            server = create_server(Project(root, Path("python"), 30))
            with (
                patch.object(Project, "manage_json", return_value={"controllers": []}),
                patch.object(Project, "manage", return_value=CommandResult(0, "Generated code: ...", "")),
                patch("simpledomcontrol_mcp.workflows.read_guidance", return_value="CONTROLLER GUIDE") as guide,
            ):
                _, result = await server.call_tool("new_controller", {"app": "library", "name": "book_list"})
                _, without = await server.call_tool(
                    "new_controller", {"app": "library", "name": "book_list", "include_guidance": False})

        guide.assert_called_once()
        self.assertEqual(guide.call_args.args[1], "controllers")
        self.assertTrue(result["ok"])
        self.assertEqual(result["guidance"], "CONTROLLER GUIDE")
        self.assertIn("result.stdout", result["next_steps"][0])
        self.assertIsNone(without["guidance"])

    async def test_library_mixins_from_the_sdc_mixin_list_are_accepted(self):
        from mcp.server.fastmcp.exceptions import ToolError
        overview = {"controllers": [{"tag": "shelf-view", "app": "library", "name": "shelf_view",
                                     "view_class": "library.sdc_views.ShelfView"}],
                    "mixins": ["sdc-auto-submit", "shelf-view"]}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            server = create_server(Project(root, Path("python"), 30))
            with (
                patch.object(Project, "manage_json", return_value=overview),
                patch.object(Project, "manage", return_value=CommandResult(0, "Generated code: ...", "")) as manage,
            ):
                await server.call_tool("new_controller", {"app": "library", "name": "book_list",
                                                          "mixins": ["sdc-auto-submit"], "include_guidance": False})
                self.assertIn("--mixins=sdc-auto-submit", manage.call_args.args)
                with self.assertRaisesRegex(ToolError, "Unknown mixin controllers: sdc-nope. Known: sdc-auto-submit"):
                    await server.call_tool("new_controller", {"app": "library", "name": "book_list",
                                                              "mixins": ["sdc-nope"]})

    async def test_where_adds_guidance_for_the_kinds_found(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        found = {"controllers": [], "models": [{"name": "Book", "editable": False}]}
        with (
            patch.object(Project, "manage_json", return_value=found),
            patch("simpledomcontrol_mcp.knowledge.guidance", return_value="MODEL GUIDE") as guide,
        ):
            _, result = await server.call_tool("project_where", {"names": ["Book"], "guidance": True})

        guide.assert_called_once()
        self.assertEqual(result["guidance"], {"sdc://guidance/models": "MODEL GUIDE"})


class ModelFinishTest(unittest.IsolatedAsyncioTestCase):
    async def test_runs_the_steps_in_order_and_stops_at_a_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            (root / "library").mkdir()
            server = create_server(Project(root, Path("python"), 30))
            ok = CommandResult(0, "[]", "")
            with patch.object(Project, "manage", return_value=ok) as manage:
                _, result = await server.call_tool("model_finish", {"app": "library", "database": "default"})
            commands = [call.args[0] for call in manage.call_args_list]
            self.assertEqual(commands, ["makemigrations", "migrate", "sdc_make_model_js", "sdc_agent"])
            self.assertEqual(manage.call_args_list[1].args, ("migrate", "--noinput", "--database=default", "library"))
            self.assertTrue(result["ok"])
            self.assertEqual(len(result["steps"]), 3)

            failed = CommandResult(1, "", "Migration error")
            with patch.object(Project, "manage", side_effect=[ok, failed]) as manage:
                _, result = await server.call_tool("model_finish", {"app": "library", "database": "default"})
            self.assertEqual(manage.call_count, 2)
            self.assertFalse(result["ok"])
            self.assertIsNone(result["check"])
