"""Behaviour checks in the target project: render a controller view, run a server method, validate a model form."""

import json
import re
from pathlib import Path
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
    result = _probe(project, "render", {"url": _controller_url(project, tag), "user": user, "args": args})
    return {"tag": tag, "user": user, **result}


def call_server_method(project: Project, tag: str, method: str, user: str | None, args: dict[str, Any]) -> dict:
    if not re.fullmatch(r"[A-Za-z_]\w*", method):
        raise ProjectError("Provide the server method name, for example count_books.")
    url = _controller_url(project, tag)
    result = _probe(project, "server_call", {"url": url, "user": user, "method": method, "args": args})
    return {"tag": tag, "method": method, "user": user, **result}


def validate_form(project: Project, model: str, data: dict[str, Any], form: FormName, pk: Any, user: str | None) -> dict:
    if not re.fullmatch(r"[A-Za-z_]\w*", model):
        raise ProjectError("Provide an SdcModel name, for example Book.")
    return _probe(project, "form", {"model": model, "form": form, "data": data, "pk": pk, "user": user})
