import argparse
from collections.abc import Callable
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import anyio.to_thread
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from . import behaviour, checks, discovery, knowledge, operations, verification, workflows
from .checks import Session, VerifyResult
from .operations import TokenResult
from .project import CommandResult, Project, ProjectError, ProjectStatus
from .verification import CheckResult, TestMode, VerificationResult
from .workflows import MigrationStatus, ModelFinishResult, WorkflowResult


def _call[Result](action: Callable[..., Result], *args) -> Result:
    try:
        return action(*args)
    except ProjectError as exc:
        raise ToolError(str(exc)) from exc


async def _call_in_thread[Result](action: Callable[..., Result], *args) -> Result:
    # FastMCP runs sync tools on its event loop. Tests and builds can take minutes,
    # so run them in a worker thread to keep the stdio session responsive.
    return await anyio.to_thread.run_sync(partial(_call, action, *args))


# Tools of the playbook (knowledge.PLAYBOOK) that Claude Code loads with the session instead of on demand
# (ToolSearch), which saves a model call per session. Other clients ignore the key.
UPFRONT = {"anthropic/alwaysLoad": True}
# A tool definition costs a few hundred tokens per model call, a ToolSearch call a whole model call (about 29k
# tokens in the benchmark), so tools that most sessions of a task use load up front; rarely used ones stay deferred.
UPFRONT_TOOLS = ("project_where", "new_controller", "new_model", "model_finish", "sdc_check", "sdc_test", "verify",
                 "docs_missing", "mcp_status", "api_token_create")


def create_server(project: Project) -> FastMCP:
    server = FastMCP(
        "SimpleDomControlMCP",
        instructions=knowledge.instructions(),
    )

    guide_sent = [False]
    session = Session(project)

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

    @server.tool(meta=UPFRONT)
    def project_where(names: list[str], show_code: bool = False, guidance: bool = False) -> dict[str, Any]:
        """Find project files for controller tags or model names.

        show_code adds the project code. guidance adds the SDC conventions for the controllers and models found.
        """
        return _call(discovery.where, project, names, show_code, guidance)

    @server.tool()
    def guidance(topic: knowledge.Topic) -> str:
        """Read SDC guidance for a topic (the same text as the resource sdc://guidance/<topic>)."""
        return _call(knowledge.guidance, project, topic)

    @server.tool()
    def project_knowledge() -> dict[str, Any]:
        """List the target's SDC management commands and resource URIs for framework guidance and app documentation."""
        return _call(knowledge.catalog, project)

    @server.tool()
    def project_describe(name: str) -> dict[str, str]:
        """Look up a view, controller or model in the project's generated teaching index."""
        return _call(knowledge.project_teaching, project, name)

    @server.tool(meta=UPFRONT)
    def new_controller(
        app: str, name: str, mixins: list[str] | None = None, include_guidance: bool = True
    ) -> WorkflowResult:
        """Scaffold a controller pair in a project app using sdc_agent new-controller. Use a snake_case name.

        The result holds the generated code (result.stdout) and the controller guidance, so no lookup is needed
        before editing. Set include_guidance false if you already read sdc://guidance/controllers.
        """
        return _call(workflows.new_controller, project, app, name, mixins or [], include_guidance)

    @server.tool(meta=UPFRONT)
    def new_model(app: str, name: str, include_guidance: bool = True) -> WorkflowResult:
        """Scaffold an SdcModel, forms, and templates using sdc_agent new-model. Use a CamelCase class name.

        The result holds the generated code (result.stdout) and the model guidance. Set include_guidance false if
        you already read sdc://guidance/models.
        """
        return _call(workflows.new_model, project, app, name, include_guidance)

    @server.tool()
    def sdc_init(update: bool = False, replace_existing: bool = False) -> WorkflowResult:
        """Scaffold SDC in Django with sdc_core registered. Set update for existing SDC projects.

        This command can rewrite integration files, including ASGI. Set replace_existing to answer yes
        when the command asks to overwrite an existing file.
        """
        return _call(workflows.initialize, project, update, replace_existing)

    @server.tool()
    def sdc_make_model_js() -> WorkflowResult:
        """Regenerate JavaScript model classes from the current Django model schema."""
        return _call(workflows.make_model_js, project)

    @server.tool()
    def sdc_update_url() -> WorkflowResult:
        """Regenerate client controller content URLs after Django routes change."""
        return _call(workflows.update_urls, project)

    @server.tool()
    def sdc_update_links() -> WorkflowResult:
        """Refresh generated SDC asset, test, and template links and organizer imports."""
        return _call(workflows.update_links, project)

    @server.tool()
    def migrations_generate(app: str | None = None, dry_run: bool = False) -> WorkflowResult:
        """Generate Django migration files for one app or all apps. Set dry_run to preview the changes."""
        return _call(workflows.migrations_generate, project, app, dry_run)

    @server.tool()
    def migrations_status(database: str = "default", app: str | None = None) -> MigrationStatus:
        """List applied and pending Django migrations for a configured database alias and an optional app."""
        return _call(workflows.migrations_status, project, database, app)

    @server.tool()
    def migrations_apply(database: str, app: str | None = None) -> WorkflowResult:
        """Apply pending migrations to an explicit Django database alias. This changes that database."""
        return _call(workflows.migrations_apply, project, database, app)

    @server.tool(meta=UPFRONT)
    def api_token_create(
        user: str, name: str, privileges: list[str], days: int | None = None, secret_file: str | None = None
    ) -> TokenResult:
        """Create an API token for the SDC REST API and runtime MCP endpoint (manage.py sdc_tokens create).

        privileges: e.g. ["model:Book:read"] or a preset such as ["read"]. days: expiry (default: none).
        secret_file: a project-relative file that receives only the secret (no newline); then the result does not
        repeat the secret.
        """
        return _call(operations.api_token_create, project, user, name, privileges, days, secret_file)

    @server.tool(meta=UPFRONT)
    def mcp_status() -> dict[str, Any]:
        """Report the runtime MCP endpoint: enabled, exposed models and the settings file to edit (SDC_MCP)."""
        return _call(operations.mcp_status, project)

    @server.tool(meta=UPFRONT)
    def docs_missing(app: str | None = None, include_guide: bool | None = None) -> dict[str, Any]:
        """List undocumented SDC models, controllers and button actions (sdc_prepare_teaching) with file and line.

        The first result of a session also holds the guide on how SDC expects them to be documented; later calls
        leave it out unless include_guide is true. complete is true when nothing is missing.
        """
        send_guide = not guide_sent[0] if include_guide is None else include_guide
        result = _call(operations.docs_missing, project, app)
        if send_guide:
            guide_sent[0] = True
        else:
            result["guide"] = "Left out: it was in an earlier docs_missing result (include_guide true repeats it)."
        return result

    @server.tool()
    async def render_view(tag: str, user: str | None = None, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Render a controller's server view as the browser loads it and return the status and HTML.

        user: a username to log in as (default: anonymous). args: the controller arguments, e.g. {"pk": 1}.
        Uses the project's database; nothing is changed.
        """
        return await _call_in_thread(behaviour.render_view, project, tag, user, args or {})

    @server.tool()
    async def call_server_method(
        tag: str, method: str, user: str | None = None, args: dict[str, Any] | None = None,
        url_args: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a server method of a controller's view (this.serverCall in the client) and return its result.

        args: the method's keyword arguments. url_args: the controller arguments its URL needs, e.g. {"pk": 1}.
        Runs over the HTTP fallback with the view's access rules, on the project's database: a method that
        writes data changes it.
        """
        return await _call_in_thread(behaviour.call_server_method, project, tag, method, user, args or {}, url_args)

    @server.tool()
    async def validate_form(
        model: str, data: dict[str, Any], form: behaviour.FormName = "create_form", pk: Any = None,
        user: str | None = None,
    ) -> dict[str, Any]:
        """Validate data against an SdcModel's create or edit form without saving; returns valid and errors.

        pk selects the record for the edit form.
        """
        return await _call_in_thread(behaviour.validate_form, project, model, data, form, pk, user)

    @server.tool(meta=UPFRONT)
    async def model_finish(app: str, database: str) -> ModelFinishResult:
        """After editing models: generate and apply the app's migrations, refresh the client models, run sdc_check.

        One call instead of migrations_generate, migrations_apply, sdc_make_model_js and sdc_check. database is
        the Django database alias to migrate (usually default). Stops at the first failed step.
        """
        return await _call_in_thread(workflows.model_finish, project, app, database)

    @server.tool(meta=UPFRONT)
    async def verify(jest: bool = True, render: bool = True, user: str | None = None) -> VerifyResult:
        """The final check of a change, in one call: SDC check, Django and Jest tests, and a render of every
        controller whose files changed in this session (with its server methods).

        done and verdict say whether anything is left; no asset build is needed for these checks. Set jest false
        to skip the Jest tests, user to render as that user (default: anonymous).
        """
        return await _call_in_thread(checks.verify, project, session, jest, render, user)

    @server.tool(meta=UPFRONT)
    async def sdc_check(strict: bool = False) -> CheckResult:
        """Run SDC consistency checks and return findings with files, lines, and fixes.

        Set strict to fail on missing documentation. Inspect findings even when ok is false.
        """
        return await _call_in_thread(verification.check, project, strict)

    @server.tool(meta=UPFRONT)
    async def sdc_test(mode: TestMode = "django", targets: list[str] | None = None) -> VerificationResult:
        """Run Django tests, Jest tests, or both through sdc_agent test.

        Use positional test labels or paths with a single suite. Results identify failed and skipped suites.
        """
        return await _call_in_thread(verification.test, project, mode, targets or [])

    @server.tool()
    async def sdc_build() -> VerificationResult:
        """Run the project's one-shot production asset build and report errors and log paths."""
        return await _call_in_thread(verification.build, project)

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


def _package_version() -> str:
    try:
        return version("simpledomcontrol-mcp")
    except PackageNotFoundError:
        return "unknown (not installed)"


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve SDC development tools over MCP stdio.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {_package_version()}")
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
