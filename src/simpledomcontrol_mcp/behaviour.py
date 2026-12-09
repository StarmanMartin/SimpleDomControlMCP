"""Behaviour checks in the target project: render a controller view, run a server method, validate a model form."""

import json
import re
from pathlib import Path
from urllib.parse import quote
from typing import Any, Literal

from .project import Project, ProjectError

FormName = Literal["create_form", "edit_form"]


def _probe(project: Project, operation: str, payload: dict) -> dict:
    probe = Path(__file__).with_name("target_behaviour.py").read_text(encoding="utf-8")
    script = f"{probe}\nreport({operation!r}, {json.dumps(payload)!r})"
    with project.write_lock:
        result = project.manage_json("shell", "--command", script, expected=("behaviour",))["behaviour"]
    if "problem" in result:
        raise ProjectError(result["problem"])
    return result


_URL_PARAM = re.compile(r"<(?:(?P<converter>\w+):)?(?P<name>\w+)>")


def _fill_url(pattern: str, values: dict[str, Any]) -> str:
    """Replace the Django URL parameters (``<int:pk>``) of a controller URL pattern with the given values."""
    missing = [match["name"] for match in _URL_PARAM.finditer(pattern) if match["name"] not in values]
    if missing:
        raise ProjectError(f"The controller URL {pattern} needs the arguments {', '.join(missing)}.")
    return _URL_PARAM.sub(
        lambda match: quote(str(values[match["name"]]), safe="/" if match["converter"] == "path" else ""), pattern)


def _controller_url(project: Project, tag: str) -> str:
    tag = tag.strip().strip("<>")
    if not re.fullmatch(r"[a-z][a-z0-9-]*", tag):
        raise ProjectError("Provide a controller tag, for example book-list.")
    data = project.manage_json("sdc_agent", "overview", "--json", "--all", expected=("controllers",))
    for item in data["controllers"]:
        if item["tag"] == tag:
            if not item.get("url"):
                raise ProjectError(f"Controller <{tag}> has no server view URL.")
            return item["url"]
    raise ProjectError(f"No controller <{tag}>. Use project_overview to list the controller tags.")


def render_view(project: Project, tag: str, user: str | None, args: dict[str, Any]) -> dict:
    pattern = _controller_url(project, tag)
    url = _fill_url(pattern, args)
    names = {match["name"] for match in _URL_PARAM.finditer(pattern)}
    query = {key: value for key, value in args.items() if key not in names}
    result = _probe(project, "render", {"url": url, "user": user, "args": query})
    return {"tag": tag, "user": user, **result}


def call_server_method(project: Project, tag: str, method: str, user: str | None, args: dict[str, Any],
                       url_args: dict[str, Any] | None = None) -> dict:
    if not re.fullmatch(r"[A-Za-z_]\w*", method):
        raise ProjectError("Provide the server method name, for example count_books.")
    url = _fill_url(_controller_url(project, tag), url_args or {})
    result = _probe(project, "server_call", {"url": url, "user": user, "method": method, "args": args})
    return {"tag": tag, "method": method, "user": user, **result}


def validate_form(project: Project, model: str, data: dict[str, Any], form: FormName, pk: Any, user: str | None) -> dict:
    if not re.fullmatch(r"[A-Za-z_]\w*", model):
        raise ProjectError("Provide an SdcModel name, for example Book.")
    return _probe(project, "form", {"model": model, "form": form, "data": data, "pk": pk, "user": user})
