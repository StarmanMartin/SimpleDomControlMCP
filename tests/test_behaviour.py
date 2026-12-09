import json
import unittest
from pathlib import Path
from unittest.mock import patch

from mcp.server.fastmcp.exceptions import ToolError

from simpledomcontrol_mcp.project import Project
from simpledomcontrol_mcp.server import create_server

OVERVIEW = {"controllers": [{"tag": "book-detail", "url": "/sdc_view/library/book_detail"}]}


def fake_manage_json(answer):
    def manage_json(self, command, *arguments, expected):
        if command == "sdc_agent":
            return OVERVIEW
        script = arguments[-1]
        call = script[script.rindex("\nreport("):]
        fake_manage_json.calls.append(call)
        return {"behaviour": answer}
    fake_manage_json.calls = []
    return manage_json


class BehaviourTest(unittest.IsolatedAsyncioTestCase):
    async def test_server_call_uses_the_controller_url_and_returns_the_data(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage_json", fake_manage_json({"status": 200, "return_data": 3})):
            _, result = await server.call_tool("call_server_method", {
                "tag": "<book-detail>", "method": "count_books", "args": {"x": 1}})
        self.assertEqual(result["return_data"], 3)
        payload = json.loads(eval(fake_manage_json.calls[0].split(", ", 1)[1].rstrip(")\n")))
        self.assertEqual(payload, {"url": "/sdc_view/library/book_detail", "user": None, "method": "count_books",
                                   "args": {"x": 1}})

    async def test_url_parameters_are_filled_from_the_arguments(self):
        global OVERVIEW
        saved = OVERVIEW
        OVERVIEW = {"controllers": [{"tag": "book-detail", "url": "/sdc_view/library/book_detail/<int:pk>"}]}
        try:
            server = create_server(Project(Path.cwd(), Path("python"), 30))
            with patch.object(Project, "manage_json", fake_manage_json({"status": 200, "html": "x"})):
                await server.call_tool("render_view", {"tag": "book-detail", "args": {"pk": 4, "q": "a"}})
                payload = json.loads(eval(fake_manage_json.calls[0].split(", ", 1)[1].rstrip(")\n")))
                self.assertEqual(payload["url"], "/sdc_view/library/book_detail/4")
                self.assertEqual(payload["args"], {"q": "a"})
                with self.assertRaisesRegex(ToolError, "needs the arguments pk"):
                    await server.call_tool("call_server_method", {"tag": "book-detail", "method": "count_books"})
        finally:
            OVERVIEW = saved

    async def test_unknown_tag_and_probe_problems_are_tool_errors(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        with patch.object(Project, "manage_json", fake_manage_json({})):
            with self.assertRaisesRegex(ToolError, "No controller <book-list>"):
                await server.call_tool("render_view", {"tag": "book-list"})
        with patch.object(Project, "manage_json", fake_manage_json({"problem": "No user 'bob'."})):
            with self.assertRaisesRegex(ToolError, "No user"):
                await server.call_tool("validate_form", {"model": "Book", "data": {}, "user": "bob"})
