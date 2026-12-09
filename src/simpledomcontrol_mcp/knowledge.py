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
    ("Something does not work (a controller does not appear, a button does nothing, a page fails)",
     "call sdc_check first: its findings name the file, line and fix. Apply the fixes, then call sdc_check and "
     "sdc_test again. Search the code only for problems sdc_check does not report."),
    ("New controller (custom element such as <book-list>)",
     "call new_controller directly: its result holds the generated code and the controller guidance. Edit the "
     "generated view, template and client controller, then verify with sdc_check and sdc_test."),
    ("New or changed data model",
     "call new_model directly: its result holds the generated code and the model guidance. Edit the fields, "
     "forms and permissions, then call model_finish with the app and the database alias (default): it "
     "generates and applies the migrations, refreshes the client models and runs sdc_check."),
    ("Runtime MCP access or API tokens",
     "mcp_status shows whether the endpoint is enabled, which models it exposes and the settings file to edit; "
     "api_token_create creates a token and can write only its secret to a file."),
    ("Documentation for the SDC AI assistant",
     "docs_missing lists what is undocumented, with file, line and the guide on how to document it; call it "
     "again until complete is true."),
    ("Behaviour that sdc_check and sdc_test do not cover",
     "optional: render_view renders a controller as a user, call_server_method runs a server method and "
     "validate_form checks data against a model form. Use them instead of shell scripts or temporary tests, "
     "not in addition to sdc_check and sdc_test when those already pass."),
    ("Change existing code",
     "project_where with the controller tags or model names, show_code true and guidance true returns the "
     "files, their code and the matching SDC conventions in one call."),
)


def instructions() -> str:
    """The server instructions: a playbook per task and the guidance topics."""
    steps = "\n".join(f"- {task}: {action}" for task, action in PLAYBOOK)
    topics = "\n".join(f"- `sdc://guidance/{topic}`: {spec[0]}" for topic, spec in GUIDANCE.items())
    return (
        "Tools for developing the configured Django project built with SimpleDomControl (SDC). They run the "
        "project's own SDC management commands, so do not run `manage.py sdc_*` commands in a shell.\n\n"
        f"Start with the workflow that fits the task:\n{steps}\n\n"
        "SDC guidance (the tool guidance with the topic, or the MCP resource; the scaffolding tools and "
        f"project_where with guidance true already include it):\n{topics}\n\n"
        "Verify changes with sdc_check, sdc_test (django, jest or all) and sdc_build; django_check runs "
        "Django's own checks. project_knowledge lists app documentation and the target's SDC commands."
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
