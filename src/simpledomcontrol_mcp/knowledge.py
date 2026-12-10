from pathlib import Path
from typing import Literal

from .project import Project, ProjectError


GUIDANCE = {
    "controllers": (
        "Controller pairs, templates, events, and server calls",
        ".claude/skills/sdc-controller/SKILL.md",
        'Call `project_where` with `{"names": ["book-list"], "show_code": true}`. '
        "Then read [Navigation](sdc://guidance/navigation) or [Testing](sdc://guidance/testing).",
    ),
    "navigation": (
        "Navigation paths, links, and controller arguments",
        ".claude/skills/sdc-controller/references/navigation.md",
        "Use `/~book-list` to open a controller by its tag. Use `project_where` to find its server route "
        "and read [Controllers](sdc://guidance/controllers).",
    ),
    "models": (
        "SdcModels, forms, permissions, migrations, and the client",
        ".claude/skills/sdc-model/SKILL.md",
        'Call `project_where` with `{"names": ["Book"], "show_code": true}` to find its class and forms. '
        "Then read [Testing](sdc://guidance/testing).",
    ),
    "testing": (
        "SDC consistency checks, Django and Jest tests, and asset builds",
        ".claude/skills/sdc-testing/SKILL.md",
        "Start with `django_check` for Django's checks. Follow the examples below for the SDC checks and asset build.",
    ),
    "api-mcp": (
        "SDC REST and runtime MCP configuration and privileges",
        ".claude/skills/sdc-api-mcp/SKILL.md",
        "Use `project_where` to inspect a model's runtime MCP exposure. Read [Models](sdc://guidance/models) for forms and permissions.",
    ),
    "teaching": (
        "Writing SDC app documentation and generating teaching artifacts",
        ".claude/skills/sdc-ai-knowledge/SKILL.md",
        "Call `project_knowledge` for app documentation, then read the URI it returns for the relevant app.",
    ),
}


PLAYBOOK = (
    ("Broken feature (controller missing, button inert, page fails)",
     "sdc_check first; its findings give file, line and fix. Search code only for what it does not report."),
    ("New controller", "new_controller (returns the generated code and the guidance), then edit those files."),
    ("New or changed model",
     "new_model with fields and access (generates them; returns code and guidance), edit only what they do not "
     "cover, then model_finish(app, database)."),
    ("MCP access or API token", "mcp_status (names the settings file), api_token_create (secret_file writes it)."),
    ("Documentation", "docs_missing until complete is true."),
    ("Existing code", "project_where(names, show_code=true, guidance=true)."),
    ("Finish",
     "verify after changing controllers, views or models; when its verdict is done, stop (no build needed). "
     "render_view, call_server_method, validate_form, sdc_test, sdc_build: only to diagnose a failure."),
)


def instructions() -> str:
    """The server instructions: a playbook per task and the guidance topics."""
    steps = "\n".join(f"- {task}: {action}" for task, action in PLAYBOOK)
    return (
        "SimpleDomControl (SDC) development tools for this Django project; use them instead of `manage.py sdc_*` in "
        f"a shell.\n{steps}\n"
        f"Guidance topics (tool guidance or sdc://guidance/<topic>): {', '.join(GUIDANCE)}."
    )


Topic = Literal["controllers", "navigation", "models", "testing", "api-mcp", "teaching"]
assert set(Topic.__args__) == set(GUIDANCE)


def _probe(project: Project, operation: str, selection: str | None = None) -> dict:
    probe = Path(__file__).with_name("target_knowledge.py").read_text(encoding="utf-8")
    script = f"{probe}\nreport({operation!r}, {selection!r})"
    result = project.manage_json("shell", "--command", script, expected=("knowledge",))["knowledge"]
    if "problem" in result:
        raise ProjectError(result["problem"])
    return result


def catalog(project: Project) -> dict:
    result = _probe(project, "catalog")
    result["discovery_available"] = "sdc_agent" in result["commands"]
    result["guidance"] = {f"sdc://guidance/{topic}": spec[0] for topic, spec in GUIDANCE.items()}
    result["project_teaching_uri"] = "sdc://knowledge/project"
    return result


def guidance(project: Project, topic: str) -> str:
    _, path, example = GUIDANCE[topic]
    result = _probe(project, "guidance", path)
    text = result["text"].replace("references/navigation.md", "sdc://guidance/navigation")
    sdc_version = result["sdc_version"] or "version unavailable"
    return f"Source: SDC {sdc_version} agent kit, `{path}`.\n\n{example}\n\n{text}"


def app_skill(project: Project, app: str) -> dict:
    return _probe(project, "app", app)


def project_teaching(project: Project, name: str | None = None) -> dict:
    if name is not None:
        name = name.strip()
        if not name:
            raise ProjectError("Provide a view, controller tag, or model name from sdc://knowledge/project.")
    return _probe(project, "project", name)
