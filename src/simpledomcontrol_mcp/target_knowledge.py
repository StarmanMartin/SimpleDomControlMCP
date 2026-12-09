"""Probe run by Django's shell in the selected project environment."""

import json
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.core.management import get_commands


def _sdc_version():
    try:
        return version("SimpleDomControl")
    except PackageNotFoundError:
        return None


def _project_artifact(root, path):
    candidate = (root / path).resolve()
    return candidate if candidate.is_relative_to(root) else None


def _app_source(config):
    root = Path.cwd().resolve()
    path = Path(config.path) / "SDC_SKILL.json"
    local = _project_artifact(root, path)
    if local and "site-packages" not in local.relative_to(root).parts:
        return local.relative_to(root).as_posix()
    return f"{config.name}/SDC_SKILL.json (installed app)"


def _catalog():
    commands = get_commands()
    return {
        "sdc_version": _sdc_version(),
        "commands": sorted(name for name in commands if name.startswith("sdc_")),
        "app_skills": [
            {"app": config.label, "source": _app_source(config), "uri": f"sdc://knowledge/apps/{config.label}"}
            for config in apps.get_app_configs()
            if (Path(config.path) / "SDC_SKILL.json").is_file()
        ],
    }


def _guidance(selection):
    try:
        from sdc_core.agent.kit import templates
    except ModuleNotFoundError as exc:
        if exc.name not in {"sdc_core", "sdc_core.agent", "sdc_core.agent.kit"}:
            raise
        return {"problem": "This target does not ship the SDC agent kit. Select an SDC version with kit support."}

    text = templates().get(Path(selection))
    if not text:
        return {"problem": "This guidance topic is missing from the target SDC agent kit."}
    return {"text": text, "sdc_version": _sdc_version()}


def _app_skill(label):
    try:
        config = apps.get_app_config(label)
    except LookupError:
        return {"problem": f"No installed Django app has the label {label!r}. Call project_knowledge for available apps."}
    path = Path(config.path) / "SDC_SKILL.json"
    source = _app_source(config)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"problem": f"No app skill found at {source}. Generate app skills with sdc_teach --per-app."}
    except (OSError, ValueError):
        return {"problem": f"Could not read the app skill at {source}. Regenerate it with sdc_teach --per-app."}
    if not isinstance(data, dict):
        return {"problem": f"The app skill at {source} must contain a JSON object."}

    missing = {
        kind: sorted(name for name, entry in data[kind].items() if not isinstance(entry, dict) or not entry.get("doc"))
        for kind in ("controllers", "models")
        if isinstance(data.get(kind), dict)
    }
    return {"source": source, "missing_documentation": missing, "skill": data}


def _project_knowledge(selection):
    try:
        from sdc_core import skill_data
    except ImportError as exc:
        if exc.name not in {"sdc_core", "sdc_core.skill_data"}:
            raise
        return {"problem": "This target does not provide SDC teaching data support. Call project_knowledge for app skills."}

    root = Path.cwd().resolve()
    base = Path(getattr(settings, "BASE_DIR", root))
    data_file = getattr(settings, "SDC_AI_SKILL_DATA_FILE", None) or "SDC_SKILL.data.json"
    data_path = _project_artifact(root, base / data_file)
    if data_path and data_path.is_file():
        data, problem = skill_data.read_skill_data_file()
        if data is None and selection:
            return {"problem": f"Could not use the project teaching data: {problem}"}
        if data is not None:
            source = data_path.relative_to(root).as_posix()
            if selection:
                text, is_error = skill_data.describe(selection, data)
                return {"problem": text} if is_error else {"text": text, "source": source}
            text = skill_data.skill_index(data)
            return {"text": text.replace("tool `describe`", "tool `project_describe`").replace(
                "`describe {", "`project_describe {"
            ), "source": source}

    if not selection:
        markdown = _project_artifact(root, skill_data.skill_file_path())
        if markdown and markdown.is_file():
            return {"text": markdown.read_text(encoding="utf-8"), "source": markdown.relative_to(root).as_posix()}
    return {
        "problem": "No usable project teaching data was found for this request. "
                   "Call project_knowledge for per-app skills or generate project teaching data with sdc_teach."
    }


def _mcp_status():
    try:
        from sdc_core.mcp.settings import exposed_models, mcp_settings
    except ImportError as exc:
        if not (exc.name or "").startswith("sdc_core"):
            raise
        return {"problem": "This target SDC version has no MCP endpoint. Update SimpleDomControl in the target."}
    import sys

    root = Path.cwd().resolve()
    module = sys.modules.get(settings.SETTINGS_MODULE)
    settings_file = _project_artifact(root, Path(module.__file__)) if module and module.__file__ else None
    configured = mcp_settings()
    return {
        "enabled": bool(configured["enabled"]),
        "configured_models": configured["models"],
        "exposed_models": exposed_models(),
        "endpoint": "/sdc_mcp/",
        "configured_in_settings": hasattr(settings, "SDC_MCP"),
        "settings_module": settings.SETTINGS_MODULE,
        "settings_file": settings_file.relative_to(root).as_posix() if settings_file else None,
    }


def report(operation, selection):
    if operation == "mcp":
        data = _mcp_status()
    elif operation == "catalog":
        data = _catalog()
    elif operation == "guidance":
        data = _guidance(selection)
    elif operation == "app":
        data = _app_skill(selection)
    else:
        data = _project_knowledge(selection)
    print(json.dumps({"knowledge": data}))
