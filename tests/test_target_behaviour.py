"""The probe that runs in the project's Django shell, with Django replaced by stubs."""
import importlib
import json
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch


def _import_probe():
    stubs = {
        "django": types.ModuleType("django"),
        "django.conf": types.ModuleType("django.conf"),
        "django.contrib": types.ModuleType("django.contrib"),
        "django.contrib.auth": types.ModuleType("django.contrib.auth"),
        "django.test": types.ModuleType("django.test"),
    }
    stubs["django.conf"].settings = SimpleNamespace(ALLOWED_HOSTS=["*"])
    stubs["django.contrib.auth"].get_user_model = lambda: None
    stubs["django.test"].Client = object
    with patch.dict(sys.modules, stubs):
        sys.modules.pop("simpledomcontrol_mcp.target_behaviour", None)
        module = importlib.import_module("simpledomcontrol_mcp.target_behaviour")
    sys.modules.pop("simpledomcontrol_mcp.target_behaviour", None)
    return module


class FakeClient:
    def __init__(self, body):
        self.body = body
        self.posts = []

    def post(self, url, data):
        self.posts.append((url, data))
        return SimpleNamespace(status_code=200, content=json.dumps(self.body).encode())


class ServerCallProbeTest(unittest.TestCase):
    def setUp(self):
        self.probe = _import_probe()

    def call(self, body):
        client = FakeClient(body)
        with patch.object(self.probe, "_client", lambda username: (client, None)):
            return self.probe._server_call("/sdc_view/library/books", None, "import_books", {"n": 2}), client

    def test_progress_is_returned_with_the_result(self):
        result, client = self.call({"_return_data": "done", "_sdc_progress": [{"step": 0}, {"step": 1}]})
        self.assertEqual(result, {"status": 200, "return_data": "done", "progress": [{"step": 0}, {"step": 1}]})
        self.assertEqual(client.posts[0][1]["_sdc_func_name"], "import_books")

    def test_long_progress_keeps_the_first_and_last_values(self):
        result, _ = self.call({"_return_data": "done", "_sdc_progress": list(range(100))})
        self.assertEqual(result["progress"], list(range(10)) + list(range(90, 100)))
        self.assertEqual(result["progress_omitted"], 80)

    def test_no_progress_key_without_progress(self):
        result, _ = self.call({"_return_data": 3})
        self.assertEqual(result, {"status": 200, "return_data": 3})


if __name__ == "__main__":
    unittest.main()
