import argparse
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from .project import CommandResult, Project, ProjectError, ProjectStatus


def create_server(project: Project) -> FastMCP:
    server = FastMCP(
        "SimpleDomControlMCP",
        instructions=(
            "Use project_status to check the configured Django project, its installed SDC version, "
            "and whether SDC is initialized. Use django_check to run Django's system checks."
        ),
    )

    @server.tool()
    def project_status() -> ProjectStatus:
        """Report the target Python and package versions and run manage.py sdc_is_installed."""
        try:
            return project.status()
        except ProjectError as exc:
            raise ToolError(str(exc)) from exc

    @server.tool()
    def django_check() -> CommandResult:
        """Run manage.py check and return its exit code, output, and diagnostics."""
        try:
            return project.django_check()
        except ProjectError as exc:
            raise ToolError(str(exc)) from exc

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
