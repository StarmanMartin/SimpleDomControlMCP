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
        self.assertIn("sdc://guidance/<topic>", text)
        for topic in knowledge.GUIDANCE:
            self.assertIn(topic, text.rsplit("\n", 1)[-1])
        # Every tool the playbook names exists (parameters such as show_code are not tools).
        named = {"sdc_check", "verify", "new_controller", "new_model", "model_finish", "project_where",
                 "mcp_status", "api_token_create", "docs_missing",
                 "render_view", "call_server_method", "validate_form"}
        for task, action in knowledge.PLAYBOOK:
            for word in action.replace(",", " ").replace(":", " ").split():
                if word.strip(".") in named:
                    self.assertIn(word.strip("."), tools, f"{task}: {word}")
        self.assertTrue(named <= tools)
        self.assertIn("sdc_check first", text)


class UpfrontToolsTest(unittest.IsolatedAsyncioTestCase):
    async def test_playbook_tools_load_upfront_and_the_rest_stay_deferred(self):
        from simpledomcontrol_mcp.server import UPFRONT_TOOLS

        server = create_server(Project(Path.cwd(), Path("python"), 30))
        tools = {tool.name: tool for tool in await server.list_tools()}
        upfront = {name for name, tool in tools.items() if (tool.meta or {}).get("anthropic/alwaysLoad") is True}
        self.assertEqual(upfront, set(UPFRONT_TOOLS))
        dumped = tools["sdc_check"].model_dump(by_alias=True, exclude_none=True)
        self.assertEqual(dumped["_meta"], {"anthropic/alwaysLoad": True})


class StartContextTest(unittest.IsolatedAsyncioTestCase):
    async def test_instructions_and_upfront_tools_stay_small(self):
        """Claude Code sends the instructions and the up-front tools on every model call (WP7.3).

        Measured with claude 2.1.340: output schemas are not sent, so only description and input schema count.
        Raise these limits only with a benchmark that shows the extra text pays for itself.
        """
        import json

        from simpledomcontrol_mcp.server import UPFRONT_TOOLS

        server = create_server(Project(Path.cwd(), Path("python"), 30))
        tools = {tool.name: tool for tool in await server.list_tools()}
        upfront = sum(len(tools[name].description or "") + len(json.dumps(tools[name].inputSchema))
                      for name in UPFRONT_TOOLS)
        self.assertLessEqual(len(server.instructions), 1200)
        self.assertLessEqual(upfront, 3500)
