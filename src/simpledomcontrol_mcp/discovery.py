import re
from pathlib import Path

from .project import Project, ProjectError, project_relative_path


_CONTROLLER_PATHS = ("view_file", "template", "js", "scss", "organizer")
_MODEL_PATHS = ("file", "js_dir")


def _with_project_paths(root: Path, entry: dict, path_keys: tuple[str, ...]) -> dict:
    paths = {
        key: project_relative_path(root, entry.get(key)) if entry.get("editable") else None
        for key in path_keys
    }
    return {**entry, **paths}


def overview(project: Project, app: str | None, include_installed: bool) -> dict:
    data = project.manage_json("sdc_agent", "overview", "--json", expected=("controllers", "models"))
    controllers = [
        {key: item[key] for key in ("app", "tag", "url", "editable", "documented")}
        for item in data["controllers"]
        if (app is None or item["app"] == app) and (include_installed or item["editable"])
    ]
    models = [
        {key: item[key] for key in ("app", "name", "fields", "editable", "documented")}
        for item in data["models"]
        if (app is None or item["app"] == app) and (include_installed or item["editable"])
    ]
    return {
        "apps": sorted({item["app"] for item in controllers + models}),
        "controllers": controllers,
        "models": models,
        "next_tool": "project_where",
    }


def where(project: Project, names: list[str], show_code: bool, guidance: bool = False) -> dict:
    names = [name.strip() for name in names]
    if not names or any(not re.fullmatch(r"[\w][\w-]*|<[\w][\w-]*>", name) for name in names):
        raise ProjectError("Provide controller tags or model names, for example book-list or Book.")

    flags = ["--json", "--show"] if show_code else ["--json"]
    try:
        data = project.manage_json("sdc_agent", "where", *flags, *names, expected=("controllers", "models"))
    except ProjectError as exc:
        if show_code and "unrecognized arguments: --show" in str(exc):
            raise ProjectError(
                "The target's sdc_agent does not support where --show. Call project_where without show_code "
                "or update SimpleDomControl in the target environment."
            ) from exc
        raise
    result = {
        "controllers": [_with_project_paths(project.root, item, _CONTROLLER_PATHS) for item in data["controllers"]],
        "models": [_with_project_paths(project.root, item, _MODEL_PATHS) for item in data["models"]],
    }
    if show_code:
        excerpts = []
        for item in data.get("code", []):
            path = project_relative_path(project.root, item.get("path"))
            if path:
                excerpts.append({**item, "path": path})
        result["code"] = excerpts
    if guidance:
        from .knowledge import guidance as read_guidance

        topics = [topic for topic, found in (("controllers", result["controllers"]), ("models", result["models"]))
                  if found]
        result["guidance"] = {}
        for topic in topics:
            try:
                result["guidance"][f"sdc://guidance/{topic}"] = read_guidance(project, topic)
            except ProjectError as exc:
                result["guidance"][f"sdc://guidance/{topic}"] = f"Guidance unavailable: {exc}"
    return result
