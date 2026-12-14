import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

from .knowledge import guidance as read_guidance
from .project import CommandResult, Project, ProjectError
from .verification import CheckResult, check as sdc_check


# Matches the directories sdc_agent skips when it reports changed files, plus test caches.
_SKIP_DIRECTORIES = {
    ".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".sdc_agent", ".idea", "static", "www", "media",
}


@dataclass(frozen=True)
class FileChanges:
    created: list[str]
    changed: list[str]
    removed: list[str]


@dataclass(frozen=True)
class WorkflowResult:
    command: list[str]
    ok: bool
    result: CommandResult | None
    error: str | None
    files: FileChanges
    next_steps: list[str]
    database: str | None
    guidance: str | None = None


@dataclass(frozen=True)
class MigrationStatus:
    database: str
    result: CommandResult


def _snapshot(root: Path) -> dict:
    files = {}
    for directory, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = [name for name in dirs if name not in _SKIP_DIRECTORIES]
        for name in dirs + names:
            path = Path(directory) / name
            try:
                info = path.lstat()
                if stat.S_ISLNK(info.st_mode):
                    state = ("link", os.readlink(path))
                elif stat.S_ISDIR(info.st_mode):
                    continue
                else:
                    state = (info.st_mode, info.st_size, info.st_mtime_ns)
            except OSError:
                # Removed during the walk or not readable: the command result matters more than this entry.
                continue
            files[path.relative_to(root).as_posix()] = state
    return files


def _run(
    project: Project,
    command: tuple[str, ...],
    next_steps: list[str],
    *,
    preflight: Callable[[], None] | None = None,
    database: str | None = None,
) -> WorkflowResult:
    with project.write_lock:
        if preflight:
            preflight()
        before = _snapshot(project.root)
        result = None
        error = None
        try:
            result = project.manage(*command)
        except ProjectError as exc:
            error = str(exc)
        after = _snapshot(project.root)

    files = FileChanges(
        created=sorted(after.keys() - before.keys()),
        changed=sorted(path for path in before.keys() & after.keys() if before[path] != after[path]),
        removed=sorted(before.keys() - after.keys()),
    )
    ok = result is not None and result.exit_code == 0
    if not ok:
        next_steps = ["Read the command diagnostics and inspect the listed changes before retrying."]
        if command[0] == "migrate":
            next_steps.append(f"Call migrations_status for database alias {database!r} to see which migrations applied.")
        elif command[0] == "sdc_agent":
            diagnostics = f"{result.stderr} {result.stdout}" if result else ""
            if "unrecognized arguments" in diagnostics and ("--field" in diagnostics or "--access" in diagnostics):
                next_steps.append("This project's SimpleDomControl predates fields and access in new-model "
                                  "(added after 0.171.2): call new_model without them and edit the model, or "
                                  "update SimpleDomControl.")
            next_steps.append("Use project_where to inspect any registered scaffold and review the listed project files.")
        elif command[0] == "sdc_init":
            diagnostics = f"{result.stderr} {result.stdout}".lower() if result else ""
            if "unknown command" in diagnostics:
                next_steps.append("Make sure sdc_core is listed in INSTALLED_APPS so Django provides sdc_init.")
            elif "initialized already" in diagnostics:
                next_steps.append("SDC is already initialized. Call sdc_init with update true to update the setup.")
    return WorkflowResult(list(command), ok, result, error, files, next_steps, database)


def _validate_app(app: str) -> None:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", app):
        raise ProjectError("Provide a Django app label, for example library.")


def _local_app(project: Project, app: str) -> Path:
    _validate_app(app)
    path = project.root / app
    if not path.is_dir() or not path.resolve().is_relative_to(project.root):
        raise ProjectError(f"App {app!r} must be an installed project app with a directory inside the project.")
    return path


def _check_artifacts(project: Project, paths: tuple[Path, ...]) -> None:
    existing = [path.relative_to(project.root).as_posix() for path in paths if path.is_symlink() or path.exists()]
    if existing:
        raise ProjectError(f"Scaffold paths already exist: {', '.join(existing)}. Inspect those paths before retrying.")


def _tag_name(name: str) -> str:
    """The custom element tag sdc_cc derives from a snake_case controller name."""
    first, *rest = name.split("_")
    camel = first + "".join(part.title() for part in rest)
    hyphenated = re.sub(r"(.)([A-Z][a-z]+)", r"\1-\2", camel)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", hyphenated).lower()


def _with_guidance(project: Project, result: WorkflowResult, topic: str, include: bool) -> WorkflowResult:
    """Attach the guidance of ``topic`` to a successful scaffold, so the agent needs no further lookup."""
    if not include or not result.ok:
        return result
    try:
        text = read_guidance(project, topic)
    except ProjectError as exc:
        text = f"Guidance unavailable: {exc}"
    return replace(result, guidance=text)


def new_controller(project: Project, app: str, name: str, mixins: list[str],
                   include_guidance: bool = True) -> WorkflowResult:
    app_path = _local_app(project, app)
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name):
        raise ProjectError("Use a snake_case controller name, for example book_list.")
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]*", mixin) for mixin in mixins):
        raise ProjectError("Provide mixin tags, for example sdc-auto-submit.")
    tag = _tag_name(name)

    def preflight() -> None:
        _check_artifacts(project, (
            app_path / "Assets" / "src" / app / "controller" / name,
            app_path / "templates" / app / "sdc" / f"{name}.html",
        ))
        data = project.manage_json("sdc_agent", "overview", "--json", expected=("controllers",))
        view_class = "".join(part.title() for part in name.split("_"))
        for item in data["controllers"]:
            # Tags are global custom elements, so a tag in any app conflicts.
            same_app = item["app"] == app and (item["name"] == name or item["view_class"].endswith(f".{view_class}"))
            if same_app or item["tag"] == tag:
                where = item.get("url") or f"{item['app']}/sdc_views.py"
                raise ProjectError(f"Controller {name!r} conflicts with {item['tag']!r} at {where}. Use project_where.")
        # Old sdc_cc versions silently drop unknown mixins, so reject them before scaffolding. "mixins" (SDC 0.173+)
        # also lists the client-only controllers of the project and of installed libraries (sdc-auto-submit).
        known = {item["tag"] for item in data["controllers"]} | set(data.get("mixins") or ())
        unknown = [mixin for mixin in mixins if mixin.replace("_", "-") not in known]
        if unknown:
            raise ProjectError(f"Unknown mixin controllers: {', '.join(unknown)}. "
                               f"Known: {', '.join(sorted(known))}.")

    mixin_args = (f"--mixins={','.join(mixins)}",) if mixins else ()
    result = _run(project, ("sdc_agent", "new-controller", app, name, *mixin_args), [
        "result.stdout lists the generated files and their code: edit them directly (no project_where needed).",
        "guidance holds the controller conventions (server calls, events, templates).",
        f"Use the controller as <{tag}></{tag}> or /~{tag}. After editing, call verify: it is the only check "
        "needed (no asset build, no separate render or server-call check).",
    ], preflight=preflight)
    return _with_guidance(project, result, "controllers", include_guidance)


ModelAccess = Literal["none", "authenticated", "all"]


def new_model(
    project: Project,
    app: str,
    name: str,
    include_guidance: bool = True,
    fields: list[str] | None = None,
    access: ModelAccess = "none",
) -> WorkflowResult:
    app_path = _local_app(project, app)
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name):
        raise ProjectError("Use a CamelCase model class name, for example BookReview.")
    fields = fields or []
    if any(not re.fullmatch(r"[a-z_][a-z0-9_]*:[a-z]+\??(:[^\s:]+)?", spec.strip()) for spec in fields):
        raise ProjectError("Give each field as name:type[?][:argument], e.g. book:fk:Book, rating:int:1..5, "
                           "comment:text?")
    options = tuple(arg for spec in fields for arg in ("--field", spec.strip()))
    if access != "none":
        options += ("--access", access)

    def preflight() -> None:
        _check_artifacts(project, (
            app_path / "Assets" / "src" / app / "models" / name,
            app_path / "templates" / app / "models" / name,
        ))
        data = project.manage_json("sdc_agent", "overview", "--json", expected=("models",))
        # SDC resolves models by case-insensitive class name across all apps.
        for item in data["models"]:
            if item["name"].casefold() == name.casefold():
                raise ProjectError(
                    f"Model {item['name']!r} already exists in {item['app']!r}. SDC model names are unique across "
                    "apps. Use project_where to inspect it."
                )

    result = _run(project, ("sdc_agent", "new-model", app, name, *options), [
        "result.stdout lists the generated files and their code"
        + (": the fields and access rule are generated; edit only what they do not cover."
           if fields else ": edit the fields, forms and permissions directly (or pass fields and access next time)."),
        "guidance holds the model conventions (SdcMeta, forms, permissions, client).",
        "Then call model_finish with the app and the database alias (default) to migrate, refresh the client "
        "models and run sdc_check in one call.",
    ], preflight=preflight)
    return _with_guidance(project, result, "models", include_guidance)


def initialize(project: Project, update: bool, replace_existing: bool) -> WorkflowResult:
    prompt_answer = "--assume-yes" if replace_existing else "--assume-no"
    args = ("--update", prompt_answer) if update else (prompt_answer,)
    return _run(project, ("sdc_init", *args), [
        "Use project_status to verify SDC setup and django_check to check the Django project.",
        "Review generated settings, routing, assets and templates. Inspect migrations_status before applying migrations.",
    ])


def make_model_js(project: Project) -> WorkflowResult:
    return _run(project, ("sdc_make_model_js",), [
        "Review the generated model classes and asset index, then follow sdc://guidance/testing to build assets.",
    ])


def update_urls(project: Project) -> WorkflowResult:
    return _run(project, ("sdc_update_url",), [
        "Use project_where to verify the route and client controller and rebuild the assets.",
    ])


def update_links(project: Project) -> WorkflowResult:
    return _run(project, ("sdc_update_links",), [
        "Review the updated links, organizer imports and ignore entries before building assets.",
    ])


def _app_args(app: str | None) -> tuple[str, ...]:
    if app is None:
        return ()
    _validate_app(app)
    return (app,)


def _database_arg(database: str) -> str:
    if not database or database != database.strip():
        raise ProjectError("Provide a configured Django database alias without spaces, for example default.")
    return f"--database={database}"


def migrations_generate(project: Project, app: str | None, dry_run: bool) -> WorkflowResult:
    preview = ("--dry-run",) if dry_run else ()
    return _run(project, ("makemigrations", "--noinput", *preview, *_app_args(app)), [
        "Call migrations_generate with dry_run false to write the migration files." if dry_run else
        "Review the migration files, then use migrations_status for the intended database alias before applying them.",
    ])


def migrations_status(project: Project, database: str, app: str | None) -> MigrationStatus:
    with project.write_lock:
        result = project.manage("showmigrations", _database_arg(database), *_app_args(app))
    return MigrationStatus(database, result)


def migrations_apply(project: Project, database: str, app: str | None) -> WorkflowResult:
    return _run(project, ("migrate", "--noinput", _database_arg(database), *_app_args(app)), [
        f"Use migrations_status for database alias {database!r} to verify applied migrations.",
    ], database=database)


@dataclass(frozen=True)
class ModelFinishResult:
    ok: bool
    steps: list[WorkflowResult]
    check: CheckResult | None
    next_steps: list[str]


def model_finish(project: Project, app: str, database: str) -> ModelFinishResult:
    """
    The steps after editing a model, in one call: makemigrations for the app, migrate on ``database``,
    sdc_make_model_js and sdc_check. Stops at the first failed step.
    """
    _local_app(project, app)
    database_arg = _database_arg(database)
    steps = []
    for step in (
        lambda: migrations_generate(project, app, False),
        lambda: _run(project, ("migrate", "--noinput", database_arg, app), [], database=database),
        lambda: make_model_js(project),
    ):
        result = step()
        steps.append(result)
        if not result.ok:
            return ModelFinishResult(False, steps, None, result.next_steps)
    try:
        report = sdc_check(project, False)
    except ProjectError as exc:
        return ModelFinishResult(False, steps, None, [
            f"Migrations applied and client models refreshed, but sdc_check failed: {exc} Call sdc_check again.",
        ])
    next_steps = ["Migrations applied and client models refreshed. Call verify as the last step; a separate form "
                  "check is not needed."] if report.ok else [
        "Fix the sdc_check findings (file, line and fix are given), then call sdc_check again.",
    ]
    return ModelFinishResult(report.ok, steps, report, next_steps)
