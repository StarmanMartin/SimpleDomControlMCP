import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simpledomcontrol_mcp.project import CommandResult, Project
from simpledomcontrol_mcp.server import create_server


class DiscoveryContractTest(unittest.IsolatedAsyncioTestCase):
    async def test_where_returns_structured_project_paths_and_omits_external_excerpts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary).resolve() / "project"
            view = root / "library" / "sdc_views.py"
            external = root.parent / "installed" / "sdc_views.py"
            data = {
                "controllers": [
                    {"app": "library", "tag": "book-edit", "view_file": str(view), "editable": True},
                    {"app": "installed", "tag": "book-edit", "view_file": str(external), "editable": False},
                ],
                "models": [],
                "code": [
                    {"path": str(view), "text": "class BookEdit(SDCView): ..."},
                    {"path": str(external), "text": "class InstalledView(SDCView): ..."},
                ],
            }
            stdout = f'Startup message\n{{"warning": "startup"}}\n{json.dumps(data, indent=2)}'
            server = create_server(Project(root, Path("python"), 30))

            with patch.object(Project, "manage", return_value=CommandResult(0, stdout, "")) as manage:
                _, structured = await server.call_tool("project_where", {"names": ["book-edit"], "show_code": True})

            manage.assert_called_once_with("sdc_agent", "where", "--json", "--show", "book-edit")
            self.assertEqual(structured["controllers"][0]["view_file"], "library/sdc_views.py")
            self.assertIsNone(structured["controllers"][1]["view_file"])
            self.assertEqual(structured["code"], [{"path": "library/sdc_views.py", "text": data["code"][0]["text"]}])
