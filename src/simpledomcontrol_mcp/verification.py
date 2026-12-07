import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .project import CommandResult, Project, ProjectError, ProjectTimeoutError, project_relative_path


TestMode = Literal["django", "jest", "all"]

_RUN_HEADER = re.compile(r"^(test-python|test-js|build): (ok\b|FAILED\b|not run:)\s*(.*)$")
_SERVER_LOG = re.compile(r"Starting server on port (\d+) \(log: ([^\r\n]+)\)")
_LOG_ERROR = re.compile(r"error|failed|cannot |not found|timed? out", re.IGNORECASE)


@dataclass(frozen=True)
class Finding:
    severity: str
    file: str | None
    line: int | None
    message: str
    fix: str


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    exit_code: int
    findings: list[Finding]
    diagnostics: str


@dataclass(frozen=True)
class Run:
    name: str
    status: Literal["passed", "failed", "skipped"]
    summary: str
    details: list[str]
    logs: list[str]
    next_steps: list[str]


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    exit_code: int
    runs: list[Run]
    diagnostics: str


def _agent(project: Project, *arguments: str) -> CommandResult:
    try:
        result = project.manage("sdc_agent", *arguments)
    except ProjectTimeoutError as exc:
        message = f"{exc} Increase the MCP server's --timeout if the run needs more time."
        if arguments[:1] == ("test",) and {"--js", "--all"} & set(arguments):
            # The Jest setup starts runserver detached, so stopping the command does not stop it.
            message += " Jest's test server may still be running on its port (8765 by default). Stop it before retrying."
        raise ProjectError(message) from exc

    if result.exit_code != 0:
        if "unknown command: 'sdc_agent'" in result.stderr.lower():
            raise ProjectError("The target project does not provide sdc_agent. Check project_status and the installed SDC version.")
        parser_error = re.search(r"(?m)^manage\.py(?: sdc_agent(?: \w+)?)?: error:", result.stderr)
        if parser_error:
            operation = " ".join(arguments)
            raise ProjectError(f"The target did not accept sdc_agent {operation!r}. {_output_excerpt(result)}")
    return result


def _output_excerpt(result: CommandResult, stdout: str | None = None) -> str:
    text = "\n".join(part.strip() for part in (result.stdout if stdout is None else stdout, result.stderr) if part.strip())
    return text if len(text) <= 3000 else "…\n" + text[-3000:]


def check(project: Project, strict: bool) -> CheckResult:
    flags = ("--strict",) if strict else ()
    with project.write_lock:
        result = _agent(project, "check", "--json", *flags)
    decoder = json.JSONDecoder()
    for match in re.finditer(r"(?m)^[ \t]*\[", result.stdout):
        start = match.end() - 1
        try:
            items, end = decoder.raw_decode(result.stdout, start)
        except ValueError:
            continue
        if not all(
            isinstance(item, dict) and all(isinstance(item.get(key), str) for key in ("severity", "message", "fix"))
            for item in items
        ):
            continue
        findings = [
            Finding(
                item["severity"],
                project_relative_path(project.root, item.get("file")) if isinstance(item.get("file"), str) else None,
                item["line"] if isinstance(item.get("line"), int) else None,
                item["message"],
                item["fix"],
            )
            for item in items
        ]
        stdout = "\n".join(part.strip() for part in (result.stdout[:start], result.stdout[end:]) if part.strip())
        return CheckResult(result.exit_code == 0, result.exit_code, findings, _output_excerpt(result, stdout))
    raise ProjectError(
        f"sdc_agent check did not return JSON findings (exit {result.exit_code}). {_output_excerpt(result)}"
    )


def _log_path(root: Path, value: str, folder: str) -> str | None:
    path = project_relative_path(root, value)
    if path and Path(path).suffix == ".log" and Path(path).is_relative_to(folder):
        return path
    return None


def _log_excerpt(root: Path, path: str) -> str:
    file = root / path
    try:
        if file.is_file():
            with file.open("rb") as stream:
                head = stream.read(4096)
                end = stream.seek(0, 2)
                stream.seek(max(len(head), end - 8192))
                return (head + b"\n" + stream.read(8192)).decode("utf-8", errors="replace")
    except OSError:
        pass
    return ""


def _run_summary(root: Path, header: re.Match[str], lines: list[str]) -> Run:
    name, label, summary = header.groups()
    status = {"ok": "passed", "FAILED": "failed", "not run:": "skipped"}[label]
    logs = []
    details = []
    for line in lines:
        line = line.strip()
        if line.startswith("full log: "):
            path = _log_path(root, line.removeprefix("full log: "), ".sdc_agent/logs")
            if path:
                logs.append(path)
        elif line:
            details.append(line[:1000])

    next_steps = []
    if status == "skipped" and "no node_modules" in summary:
        install = "yarn install" if "`yarn install`" in summary else "npm install"
        next_steps.append(f"Run `{install}` in the target project and retry.")
    if status == "failed":
        log_text = "\n".join(_log_excerpt(root, path) for path in logs)
        server = _SERVER_LOG.search(log_text) if name == "test-js" else None
        if server:
            path = _log_path(root, server.group(2), "Assets/tests/logs")
            if path:
                logs.append(path)
                log_text += "\n" + _log_excerpt(root, path)
        failure_text = "\n".join([summary, *details, log_text]).lower()
        if name == "test-js" and re.search(r"eaddrinuse|port is already in use|address already in use", failure_text):
            port = server.group(1) if server else "8765"
            next_steps.append(f"Stop the process using Jest's test-server port {port}, then retry the Jest tests.")
        if not details:
            errors = [line.strip()[:500] for line in log_text.splitlines() if _LOG_ERROR.search(line)]
            details.extend(list(dict.fromkeys(errors))[-6:])
        if logs:
            next_steps.append(f"Open {logs[0]} for the full output.")
    return Run(name, status, summary[:1000], details[:24], logs, next_steps)


def _report(project: Project, result: CommandResult, expected: tuple[str, ...]) -> VerificationResult:
    runs = []
    diagnostics = []
    lines = result.stdout.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        header = _RUN_HEADER.match(line)
        index += 1
        if header is None:
            if line.strip():
                diagnostics.append(line)
            continue
        details = []
        while index < len(lines) and lines[index].startswith("  "):
            details.append(lines[index])
            index += 1
        runs.append(_run_summary(project.root, header, details))

    missing = [name for name in expected if not any(run.name == name for run in runs)]
    if not runs:
        raise ProjectError(f"sdc_agent produced no verification summary (exit {result.exit_code}). {_output_excerpt(result)}")
    if missing:
        diagnostics.append(f"No result was reported for {', '.join(missing)}.")
    ok = result.exit_code == 0 and not missing and all(run.status == "passed" for run in runs)
    return VerificationResult(ok, result.exit_code, runs, _output_excerpt(result, "\n".join(diagnostics)))


def test(project: Project, mode: TestMode, targets: list[str]) -> VerificationResult:
    if mode == "all" and targets:
        raise ProjectError("Use mode django or jest to filter tests by label or path.")
    if any(not target.strip() or target.lstrip().startswith("-") for target in targets):
        raise ProjectError("Provide positional Django test labels or Jest paths, without runner flags.")
    flag, expected = {
        "django": ((), ("test-python",)),
        "jest": (("--js",), ("test-js",)),
        "all": (("--all",), ("test-python", "test-js")),
    }[mode]
    with project.write_lock:
        return _report(project, _agent(project, "test", *flag, *targets), expected)


def build(project: Project) -> VerificationResult:
    with project.write_lock:
        return _report(project, _agent(project, "build"), ("build",))
