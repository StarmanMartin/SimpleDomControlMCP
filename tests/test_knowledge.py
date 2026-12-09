import unittest
from pathlib import Path

from simpledomcontrol_mcp import knowledge
from simpledomcontrol_mcp.project import Project
from simpledomcontrol_mcp.server import create_server


class InstructionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_instructions_name_the_workflows_and_every_guidance_topic(self):
        server = create_server(Project(Path.cwd(), Path("python"), 30))
        text = server.instructions
        self.assertEqual(text, knowledge.instructions())
        tools = {tool.name for tool in await server.list_tools()}
        for topic in knowledge.GUIDANCE:
            self.assertIn(f"sdc://guidance/{topic}", text)
        # Every tool the playbook names exists (parameters such as show_code are not tools).
        named = {"sdc_check", "sdc_test", "new_controller", "new_model", "model_finish", "project_where",
                 "mcp_status", "api_token_create", "docs_missing",
                 "render_view", "call_server_method", "validate_form"}
        for task, action in knowledge.PLAYBOOK:
            for word in action.replace(",", " ").replace(":", " ").split():
                if word.strip(".") in named:
                    self.assertIn(word.strip("."), tools, f"{task}: {word}")
        self.assertTrue(named <= tools)
        self.assertIn("call sdc_check first", text)


class UpfrontToolsTest(unittest.IsolatedAsyncioTestCase):
    async def test_playbook_tools_load_upfront_and_the_rest_stay_deferred(self):
        from simpledomcontrol_mcp.server import UPFRONT_TOOLS

        server = create_server(Project(Path.cwd(), Path("python"), 30))
        tools = {tool.name: tool for tool in await server.list_tools()}
        upfront = {name for name, tool in tools.items() if (tool.meta or {}).get("anthropic/alwaysLoad") is True}
        self.assertEqual(upfront, set(UPFRONT_TOOLS))
        dumped = tools["sdc_check"].model_dump(by_alias=True, exclude_none=True)
        self.assertEqual(dumped["_meta"], {"anthropic/alwaysLoad": True})
