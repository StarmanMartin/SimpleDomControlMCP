import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp.exceptions import ToolError

from simpledomcontrol_mcp.project import CommandResult, Project
from simpledomcontrol_mcp.server import create_server

TOKEN_OUTPUT = "Token 7 for admin (model:Book:read), expires never\nIt is shown only now:\nsdc_SECRET123\n"
TEACHING_OUTPUT = """# How to document
Write docstrings.

## Undocumented models and controllers

- Model `Author` (library): library/models.py:12
- Controller `<book-detail>` (library): library/Assets/src/library/controller/book_detail/book_detail.js:4, server view `library.sdc_views.BookDetail`
- Model `Other` (shop): shop/models.py:3

## Undocumented button actions

- Button action `toggle()` of `<book-detail>` (library): library/Assets/src/library/controller/book_detail/book_detail.js:?
"""


class TokenTest(unittest.IsolatedAsyncioTestCase):
    async def test_secret_file_gets_only_the_secret_and_the_result_omits_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve()
            server = create_server(Project(root, Path("python"), 30))
            with patch.object(Project, "manage", return_value=CommandResult(0, TOKEN_OUTPUT, "")) as manage:
                _, result = await server.call_tool("api_token_create", {
                    "user": "admin", "name": "reader", "privileges": ["model:Book:read"], "secret_file": "mcp_token.txt"})
            self.assertEqual((root / "mcp_token.txt").read_bytes(), b"sdc_SECRET123")
        manage.assert_called_once_with("sdc_tokens", "create", "--user", "admin", "--name", "reader",
                                       "--privileges", "model:Book:read")
        self.assertIsNone(result["secret"])
        self.assertEqual(result["secret_file"], "mcp_token.txt")
        self.assertNotIn("SECRET", str(result))

    async def test_secret_file_outside_the_project_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            server = create_server(Project(Path(temporary).resolve(), Path("python"), 30))
            with patch.object(Project, "manage") as manage, self.assertRaisesRegex(ToolError, "inside the project"):
                await server.call_tool("api_token_create", {
                    "user": "admin", "name": "x", "privileges": ["read"], "secret_file": "../token.txt"})
        manage.assert_not_called()

    async def test_without_file_the_secret_is_returned(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage", return_value=CommandResult(0, TOKEN_OUTPUT, "")):
            _, result = await server.call_tool("api_token_create", {
                "user": "admin", "name": "x", "privileges": ["read"], "days": 30})
        self.assertEqual(result["secret"], "sdc_SECRET123")


class DocsMissingTest(unittest.IsolatedAsyncioTestCase):
    async def test_parses_the_teaching_report_and_filters_by_app(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage", return_value=CommandResult(0, TEACHING_OUTPUT, "")):
            _, result = await server.call_tool("docs_missing", {"app": "library"})
        self.assertFalse(result["complete"])
        self.assertEqual([(item["kind"], item["name"]) for item in result["missing"]], [
            ("model", "Author"), ("controller", "book-detail"), ("button_action", "book-detail.toggle")])
        self.assertEqual(result["missing"][0]["line"], 12)
        self.assertIsNone(result["missing"][2]["line"])
        self.assertIn("Write docstrings.", result["guide"])

    async def test_controller_without_line_is_listed_not_skipped(self):
        report = ("## Undocumented models and controllers\n\n"
                  "- Controller `<book-list>` (library): library/Assets/src/library/controller/book_list/book_list.js:None,"
                  " server view `library.sdc_views.BookList`\n")
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage", return_value=CommandResult(0, report, "")):
            _, result = await server.call_tool("docs_missing", {})
        self.assertFalse(result["complete"])
        self.assertEqual([(item["kind"], item["name"], item["line"]) for item in result["missing"]],
                         [("controller", "book-list", None)])


class DocsGuideOnceTest(unittest.IsolatedAsyncioTestCase):
    async def test_guide_is_sent_once_per_session_unless_requested(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage", return_value=CommandResult(0, TEACHING_OUTPUT, "")):
            _, first = await server.call_tool("docs_missing", {})
            _, second = await server.call_tool("docs_missing", {})
            _, again = await server.call_tool("docs_missing", {"include_guide": True})
        self.assertIn("Write docstrings.", first["guide"])
        self.assertTrue(second["guide"].startswith("Left out"))
        self.assertIn("Write docstrings.", again["guide"])
