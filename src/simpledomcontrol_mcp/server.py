import argparse
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from . import discovery, knowledge
from .project import CommandResult, Project, ProjectError, ProjectStatus


def _call[Result](action: Callable[..., Result], *args) -> Result:
    try:
        return action(*args)
    except ProjectError as exc:
        raise ToolError(str(exc)) from exc


def create_server(project: Project) -> FastMCP:
    server = FastMCP(
        "SimpleDomControlMCP",
        instructions=(
            "Use project_status to check the configured Django project, its installed SDC version, "
            "and whether SDC is initialized. Use project_overview to find controllers and models, then "
            "project_where for their paths and optional project code. Call project_knowledge for available "
            "guidance and app documentation, and read the matching sdc:// resource before editing. "
            "Use django_check to run Django's system checks."
        ),
    )

    @server.tool()
    def project_status() -> ProjectStatus:
        """Report the target Python and package versions and run manage.py sdc_is_installed."""
        return _call(project.status)

    @server.tool()
    def django_check() -> CommandResult:
        """Run manage.py check and return its exit code, output, and diagnostics."""
        return _call(project.django_check)

    @server.tool()
    def project_overview(app: str | None = None, include_installed: bool = False) -> dict[str, Any]:
        """List SDC apps with controllers and models. Filter by Django app label or include installed app metadata."""
        return _call(discovery.overview, project, app, include_installed)

    @server.tool()
    def project_where(names: list[str], show_code: bool = False) -> dict[str, Any]:
        """Find project files for controller tags or model names. Request show_code for excerpts from the project."""
        return _call(discovery.where, project, names, show_code)

    @server.tool()
    def project_knowledge() -> dict[str, Any]:
        """List the target's SDC management commands and resource URIs for framework guidance and app documentation."""
        return _call(knowledge.catalog, project)

    @server.tool()
    def project_describe(name: str) -> dict[str, str]:
        """Look up a view, controller or model in the project's generated teaching index."""
        return _call(knowledge.project_teaching, project, name)

    for topic, (title, _, _) in knowledge.GUIDANCE.items():
        server.resource(
            f"sdc://guidance/{topic}",
            name=topic,
            title=title,
            description=f"{title}, from the target's SDC agent kit.",
            mime_type="text/markdown",
        )(
            partial(knowledge.guidance, project, topic)
        )

    @server.resource("sdc://knowledge/apps/{app}", mime_type="application/json")
    def app_skill(app: str) -> dict:
        """Read a named app's SDC_SKILL.json with its provenance and missing documentation."""
        return knowledge.app_skill(project, app)

    @server.resource("sdc://knowledge/project", mime_type="text/markdown")
    def teaching_index() -> str:
        """Read the project teaching index or an existing teaching Markdown file."""
        result = knowledge.project_teaching(project)
        return f"Source: `{result['source']}`.\n\n{result['text']}"

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve SDC development tools over MCP stdio.")
    parser.add_argument("--project", required=True, type=Path, help="Django project root containing manage.py")
    launcher = parser.add_mutually_exclusive_group()
    launcher.add_argument("--python", type=Path, help="Target Python path, relative to the project or absolute")
    launcher.add_argument("--uv", action="store_true", help="Select Python from the target project's uv environment")
    parser.add_argument("--timeout", type=int, default=30, help="Command timeout in seconds (default: 30)")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        project = Project.configure(args.project, args.python, args.uv, args.timeout)
    except ProjectError as exc:
        parser.error(str(exc))
    create_server(project).run(transport="stdio")
