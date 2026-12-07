"""Verify an installed release over MCP stdio against a disposable SDC project."""

import argparse
import asyncio
import json
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AnyUrl


def prepare_project(root: Path, python: str) -> None:
    subprocess.run([python, "-m", "django", "startproject", "library", "."], cwd=root, check=True)
    subprocess.run([python, "manage.py", "startapp", "catalog"], cwd=root, check=True)
    settings = root / "library/settings.py"
    settings.write_text(settings.read_text().replace(
        "INSTALLED_APPS = [", 'INSTALLED_APPS = [\n    "sdc_core",\n    "catalog",', 1
    ))
    (root / "static").mkdir()


def edit(root: Path, path: str, old: str, new: str) -> None:
    target = (root / path).resolve()
    target.relative_to(root)
    text = target.read_text(encoding="utf-8")
    assert old in text, f"Could not find the edit location in {path}"
    target.write_text(text.replace(old, new, 1), encoding="utf-8")


def first(items, description: str):
    for item in items:
        return item
    raise AssertionError(f"MCP returned no {description}")


async def call(client: ClientSession, tool: str, **arguments) -> dict:
    result = await client.call_tool(tool, arguments)
    assert not result.isError and result.structuredContent is not None, (tool, result)
    return result.structuredContent


async def passed(client: ClientSession, tool: str, **arguments) -> dict:
    result = await call(client, tool, **arguments)
    assert result["ok"], (tool, result)
    return result


async def scaffold(client: ClientSession, project: Path) -> tuple[dict, str]:
    result = await passed(client, "new_controller", app="catalog", name="review_page")
    test_file = first((path for path in result["files"]["created"] if path.endswith(".test.js")), "generated Jest test")
    await passed(client, "new_model", app="catalog", name="BookReview")
    project_map = await call(client, "project_overview", app="catalog")
    assert "review-page" in {item["tag"] for item in project_map["controllers"]}, project_map
    assert "BookReview" in {item["name"] for item in project_map["models"]}, project_map

    locations = await call(client, "project_where", names=["review-page", "BookReview"], show_code=True)
    controller = locations["controllers"][0]
    model_path = locations["models"][0]["file"]
    edit(project, model_path, "class BookReview(models.Model, SdcModel):",
         "class BookReview(models.Model, SdcModel):\n    title = models.CharField(max_length=100)\n")
    preview = await passed(client, "migrations_generate", app="catalog", dry_run=True)
    assert not any("/migrations/" in path for path in preview["files"]["created"]), preview
    migration = await passed(client, "migrations_generate", app="catalog")
    assert "catalog/migrations/0001_initial.py" in migration["files"]["created"], migration
    pending = await call(client, "migrations_status", database="default", app="catalog")
    assert "[ ] 0001_initial" in pending["result"]["stdout"], pending
    await passed(client, "migrations_apply", database="default")
    applied = await call(client, "migrations_status", database="default", app="catalog")
    assert "[X] 0001_initial" in applied["result"]["stdout"], applied
    with sqlite3.connect(project / "db.sqlite3") as database:
        assert "title" in {row[1] for row in database.execute("pragma table_info(catalog_bookreview)")}
    await passed(client, "sdc_make_model_js")
    assert (project / "Assets/src/models/BookReview.js").is_file()
    print("Scaffolding: discovered the pair and model, applied the migration, and generated client models.", flush=True)
    return controller, test_file


def add_server_call(project: Path, controller: dict, test_file: str) -> None:
    edit(project, controller["view_file"], "return render(request, self.template_name), {}",
         """return render(request, self.template_name), {}

    def review_count(self, channel, **kwargs):
        return {"count": 37}
""")
    edit(project, controller["template"], "<h2>ReviewPage</h2>",
         '<button sdc_click="show_count">Review count</button>\n<span class="review-count"></span>')
    edit(project, controller["js"], "    onLoad($html) {",
         """    async show_count() {
        const result = await this.serverCall('review_count', {});
        this.find('.review-count').text(result.count);
        return result;
    }

    onLoad($html) {""")
    edit(project, test_file, "<div><h1>Controller Loaded</h1></div>",
         '<div><button sdc_click="show_count">Review count</button><span class="review-count"></span></div>')
    edit(project, test_file, "    test('Load Content',",
         """    test('calls Django and displays the review count', async () => {
        expect(await controller.show_count()).toEqual({count: 37});
        expect(controller.find('.review-count').text()).toBe('37');
    });

    test('Load Content',""")


async def verify(client: ClientSession, project: Path, node_modules: Path) -> None:
    await passed(client, "sdc_init")
    status = await call(client, "project_status")
    assert status["sdc_initialized"], status
    print(f"Connected to SDC {status['sdc_version']} with Django {status['django_version']}.", flush=True)

    knowledge = await call(client, "project_knowledge")
    assert knowledge["discovery_available"], knowledge
    for topic, terms in (
        ("controllers", ("serverCall", "sdc_click", "channel, **kwargs")),
        ("models", ("SdcMeta", "permissions")),
        ("testing", ("sdc_agent check", "sdc_agent build")),
    ):
        uri = first((uri for uri in knowledge["guidance"] if uri.endswith(f"/{topic}")), f"{topic} guidance")
        resource = await client.read_resource(AnyUrl(uri))
        assert all(term.lower() in resource.contents[0].text.lower() for term in terms), uri

    controller, test_file = await scaffold(client, project)
    (project / "node_modules").symlink_to(node_modules, target_is_directory=True)
    manifest = project / "package.json"
    config = json.loads(manifest.read_text())
    config["scripts"]["sdc_test"] += " --runInBand --verbose"
    manifest.write_text(json.dumps(config), encoding="utf-8")
    (project / "Assets/.sdc_env").write_text("COPY_DEFAULT_DB=0\nDB_PYTHON_SCRIPT=0\nJSON_DATA_DUMP=0\n")
    add_server_call(project, controller, test_file)

    url = controller["url"]
    edit(project, controller["js"], f'this.contentUrl = "{url}"', 'this.contentUrl = "/sdc_view/wrong"')
    check = await call(client, "sdc_check")
    assert not check["ok"] and check["exit_code"] != 0, check
    finding = first((item for item in check["findings"] if "contentUrl" in item["message"]), "contentUrl finding")
    assert finding["file"] == controller["js"] and finding["line"], finding
    reported_line = (project / finding["file"]).read_text(encoding="utf-8").splitlines()[finding["line"] - 1]
    assert "this.contentUrl" in reported_line, (finding, reported_line)
    edit(project, finding["file"], 'this.contentUrl = "/sdc_view/wrong"', finding["fix"].removeprefix("set "))
    await passed(client, "sdc_check")
    print("Diagnosis: fixed the controller using the file, line, and suggested edit from MCP.", flush=True)

    await passed(client, "sdc_build")
    tests = await passed(client, "sdc_test", mode="all")
    assert [run["status"] for run in tests["runs"]] == ["passed", "passed"], tests
    jest = first((run for run in tests["runs"] if run["name"] == "test-js"), "Jest run")
    log = project / jest["logs"][0]
    assert "calls Django and displays the review count" in log.read_text(encoding="utf-8"), jest
    print("Verification: production assets built and Django and Jest passed, including the live server call.", flush=True)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, help="Absolute path to the uv-installed sdc-mcp executable")
    parser.add_argument("--target-python", type=Path, required=True, help="Django interpreter with the published SDC wheel installed")
    parser.add_argument("--node-modules", type=Path, required=True, help="Node dependencies for a compatible SDC project")
    parser.add_argument("--timeout", type=int, default=120, help="Per-command timeout of the MCP server in seconds (default: 120)")
    args = parser.parse_args()
    if not __debug__:
        parser.error("the checks use assert statements. Run the script without -O.")
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    node_modules = args.node_modules.resolve(strict=True)
    # Keep the venv symlink (no resolve) but make the path independent of the temporary project's cwd.
    target_python = str(args.target_python.expanduser().absolute())
    with tempfile.TemporaryDirectory(prefix="sdc-mcp-release-") as directory:
        root = Path(directory).resolve()
        prepare_project(root, target_python)
        params = StdioServerParameters(
            command=args.server,
            args=["--project", str(root), "--python", target_python, "--timeout", str(args.timeout)],
            env={"PATH": os.environ["PATH"]},
        )
        # About 20 MCP calls each run up to --timeout; sdc_init, sdc_build and sdc_test dominate.
        # Leave room for them so the session is not cancelled before a call reports its own timeout.
        async with asyncio.timeout(args.timeout * 8):
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    response = await client.initialize()
                    assert response.serverInfo.name == "SimpleDomControlMCP", response
                    await verify(client, root, node_modules)


if __name__ == "__main__":
    asyncio.run(main())
