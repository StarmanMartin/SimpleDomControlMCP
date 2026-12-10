"""Project operations that agents otherwise ran in a shell: API tokens, runtime MCP status, documentation status."""

import os
import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from .knowledge import _probe
from .project import Project, ProjectError


@dataclass(frozen=True)
class TokenResult:
    ok: bool
    summary: str
    secret: str | None
    secret_file: str | None
    next_steps: list[str]


def _secret_path(project: Project, secret_file: str) -> Path:
    path = (project.root / secret_file).resolve()
    if not path.is_relative_to(project.root) or path == project.root or path.is_dir():
        raise ProjectError("secret_file must be a file path inside the project, for example mcp_token.txt.")
    if not path.parent.is_dir():
        raise ProjectError(f"The directory of secret_file {secret_file!r} does not exist. Create it or choose another path.")
    return path


def _write_secret(path: Path, secret: str) -> None:
    """Write only the secret, readable by the owner alone."""
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
        stream.write(secret)
    with suppress(OSError):
        path.chmod(0o600)


def api_token_create(project: Project, user: str, name: str, privileges: list[str], days: int | None,
                     secret_file: str | None) -> TokenResult:
    """``manage.py sdc_tokens create``; with ``secret_file`` the secret is written there (no newline) and not returned."""
    if not user.strip() or not name.strip():
        raise ProjectError("Provide the username of the token owner and a token name.")
    if not privileges or any(not re.fullmatch(r"[\w:*.-]+", item) for item in privileges):
        raise ProjectError("Provide privileges such as model:Book:read, or a preset such as read.")
    if days is not None and days <= 0:
        raise ProjectError("days must be a positive number of days.")
    path = _secret_path(project, secret_file) if secret_file else None
    arguments = ["create", "--user", user, "--name", name, "--privileges", ",".join(privileges)]
    if days is not None:
        arguments += ["--days", str(days)]
    with project.write_lock:
        result = project.manage("sdc_tokens", *arguments)
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        if result.exit_code != 0 or "It is shown only now:" not in lines or lines[-1] == "It is shown only now:":
            diagnostics = (result.stderr or result.stdout)[-2000:]
            raise ProjectError(f"manage.py sdc_tokens create failed (exit {result.exit_code}). {diagnostics}")
        secret = lines[-1]
        summary = next((line for line in lines if line.startswith("Token ")), "")
        if path is not None:
            try:
                _write_secret(path, secret)
            except OSError as exc:
                # The token exists now: return the secret rather than lose it.
                return TokenResult(True, summary, secret, None, [
                    f"Could not write {secret_file}: {exc}. The secret is shown only now. Clients send it as "
                    "Authorization: Bearer <secret>.",
                ])
    if path is not None:
        relative = path.relative_to(project.root).as_posix()
        return TokenResult(True, summary, None, relative, [
            f"The secret is in {relative} (no trailing newline); it is not repeated here. Clients send it as "
            "Authorization: Bearer <secret>. The token needs no further check; mcp_status confirms SDC_MCP.",
        ])
    return TokenResult(True, summary, secret, None, [
        "The secret is shown only now. Clients send it as Authorization: Bearer <secret>.",
    ])


def mcp_status(project: Project) -> dict:
    """Whether the runtime MCP endpoint is enabled, which models it exposes and where SDC_MCP is configured."""
    result = _probe(project, "mcp")
    result["next_steps"] = [
        f"Configure SDC_MCP in {result.get('settings_file') or 'the settings module'}, for example "
        "SDC_MCP = {'enabled': True, 'models': ['Book']}, then call mcp_status again. Read sdc://guidance/api-mcp "
        "for privileges and token presets.",
    ]
    return result


_ITEM = re.compile(
    r"^- (?:Model `(?P<model>[^`]+)`|Controller `<(?P<controller>[^>]+)>`|Button action `(?P<action>[^`]+)\(\)` of "
    r"`<(?P<owner>[^>]+)>`) \((?P<app>[^)]+)\): (?P<file>[^:,]+):(?P<line>\d+|\?|None)"
)


def docs_missing(project: Project, app: str | None) -> dict:
    """What ``sdc_prepare_teaching`` reports as undocumented, as a list, plus its guide on how to document."""
    result = project.manage("sdc_prepare_teaching")
    if result.exit_code != 0:
        raise ProjectError(f"manage.py sdc_prepare_teaching failed (exit {result.exit_code}). "
                           f"{(result.stderr or result.stdout)[-2000:]}")
    guide, _, listing = result.stdout.partition("## Undocumented models and controllers")
    missing = []
    for line in listing.splitlines():
        match = _ITEM.match(line.strip())
        if not match or (app and match["app"] != app):
            continue
        kind = "model" if match["model"] else "controller" if match["controller"] else "button_action"
        missing.append({
            "kind": kind,
            "name": match["model"] or match["controller"] or f"{match['owner']}.{match['action']}",
            "app": match["app"],
            "file": match["file"],
            "line": int(match["line"]) if match["line"].isdigit() else None,
        })
    return {
        "complete": not missing,
        "missing": missing,
        "guide": guide.strip(),
        "next_steps": ["Document the listed items as the guide describes, then call docs_missing again."]
        if missing else ["Nothing is undocumented."],
    }
