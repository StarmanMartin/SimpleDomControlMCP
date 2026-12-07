import os
import re
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .project import CommandResult, Project, ProjectError


_SKIP_DIRECTORIES = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache"}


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
            except FileNotFoundError:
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
            next_steps.append("Use project_where to inspect any registered scaffold and review the listed project files.")
        elif command[0] == "sdc_init":
            next_steps.append("Make sure sdc_core is listed in INSTALLED_APPS so Django provides sdc_init.")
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


def new_controller(project: Project, app: str, name: str, mixins: list[str]) -> WorkflowResult:
    app_path = _local_app(project, app)
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name):
        raise ProjectError("Use a snake_case controller name, for example book_list.")
    if any(not re.fullmatch(r"[a-z][a-z0-9_-]*", mixin) for mixin in mixins):
        raise ProjectError("Provide mixin tags, for example sdc-auto-submit.")

    def preflight() -> None:
        _check_artifacts(project, (
            app_path / "Assets" / "src" / app / "controller" / name,
            app_path / "templates" / app / "sdc" / f"{name}.html",
        ))
        data = project.manage_json("sdc_agent", "overview", "--json", expected=("controllers",))
        view_class = "".join(part.title() for part in name.split("_"))
        for item in data["controllers"]:
            if item["app"] == app and (item["name"] == name or item["view_class"].endswith(f".{view_class}")):
                where = item.get("url") or f"{app}/sdc_views.py"
                raise ProjectError(f"Controller {name!r} conflicts with {item['tag']!r} at {where}. Use project_where.")

    mixin_args = (f"--mixins={','.join(mixins)}",) if mixins else ()
    return _run(project, ("sdc_agent", "new-controller", app, name, *mixin_args), [
        f"Use project_where with {name.replace('_', '-')!r} to locate the generated view, template and client controller.",
        "Read sdc://guidance/controllers before editing. Run django_check and follow sdc://guidance/testing to build assets.",
    ], preflight=preflight)


def new_model(project: Project, app: str, name: str) -> WorkflowResult:
    app_path = _local_app(project, app)
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name):
        raise ProjectError("Use a CamelCase model class name, for example BookReview.")

    def preflight() -> None:
        _check_artifacts(project, (
            app_path / "Assets" / "src" / app / "models" / name,
            app_path / "templates" / app / "models" / name,
        ))
        data = project.manage_json("sdc_agent", "overview", "--json", expected=("models",))
        if any(item["app"] == app and item["name"].casefold() == name.casefold() for item in data["models"]):
            raise ProjectError(f"Model {name!r} already exists in {app!r}. Use project_where to inspect it.")

    return _run(project, ("sdc_agent", "new-model", app, name), [
        f"Use project_where with {name!r} to find the model, forms, and templates.",
        "Read sdc://guidance/models, edit fields and permissions, then call migrations_generate.",
        "Call sdc_make_model_js after schema changes to refresh the client model classes.",
    ], preflight=preflight)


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
    if not database.strip():
        raise ProjectError("Provide a configured Django database alias, for example default.")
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
