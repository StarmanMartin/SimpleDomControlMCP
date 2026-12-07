import json
import os
import re
import signal
import subprocess
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock


_VERSION_PROBE = """
import json
from importlib.metadata import PackageNotFoundError, version

versions = {}
for name in ("Django", "SimpleDomControl"):
    try:
        versions[name] = version(name)
    except PackageNotFoundError:
        versions[name] = None
print(json.dumps(versions))
"""


class ProjectError(Exception):
    """An error the user can act on in the configured project."""


class ProjectTimeoutError(ProjectError):
    """A project command exceeded the configured time limit."""


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class ProjectStatus:
    project_root: str
    python: str
    django_version: str | None
    sdc_version: str | None
    sdc_initialized: bool | None
    installation_check: CommandResult | None
    hint: str | None


def _run(arguments: list[str], root: Path, timeout: int, description: str) -> CommandResult:
    env = os.environ.copy()
    # Use the selected project's Python paths and let manage.py set its default.
    for name in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH", "DJANGO_SETTINGS_MODULE"):
        env.pop(name, None)

    separate_group = os.name == "posix"
    try:
        with subprocess.Popen(
            arguments,
            cwd=root,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            start_new_session=separate_group,
        ) as process:
            try:
                stdout, stderr = process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as exc:
                # sdc_agent starts test and build subprocesses. Stop the group on POSIX
                # so ordinary children do not keep running after the MCP call has ended.
                try:
                    if separate_group:
                        os.killpg(process.pid, signal.SIGKILL)
                    else:
                        process.kill()
                except ProcessLookupError:
                    pass
                except OSError:
                    # Leaving the block waits for the process, so make sure it is stopped.
                    with suppress(OSError):
                        process.kill()
                unit = "second" if timeout == 1 else "seconds"
                raise ProjectTimeoutError(f"{description} timed out after {timeout} {unit} in {root}.") from exc
            return CommandResult(process.returncode, stdout.strip(), stderr.strip())
    except OSError as exc:
        raise ProjectError(f"Could not run {arguments[0]} in {root}. {exc}") from exc


def project_relative_path(root: Path, value: str | None) -> str | None:
    if not value:
        return None
    try:
        relative = (root / value).resolve().relative_to(root)
    except (OSError, RuntimeError, ValueError):
        return None
    if {"site-packages", ".venv"} & set(relative.parts):
        return None
    return relative.as_posix()


@dataclass(frozen=True)
class Project:
    root: Path
    python: Path
    timeout: int
    write_lock: Lock = field(default_factory=Lock, init=False, repr=False, compare=False)

    @classmethod
    def configure(cls, root: Path, python: Path | None, use_uv: bool, timeout: int) -> "Project":
        root = root.expanduser().resolve()
        if not (root / "manage.py").is_file():
            raise ProjectError(f"No manage.py found in {root}. Point --project at the Django project root.")

        if use_uv:
            if not (root / "pyproject.toml").is_file():
                raise ProjectError(f"No pyproject.toml found in {root}. Use --python for a non-uv project.")
            result = _run(
                [
                    "uv", "run", "--project", str(root), "--no-sync", "--no-active",
                    "--no-python-downloads", "python", "-c", "import sys; print(sys.executable)",
                ],
                root,
                timeout,
                "uv interpreter selection",
            )
            if result.exit_code != 0:
                details = result.stderr or result.stdout
                raise ProjectError(f"Could not select the uv interpreter in {root}. Run uv sync there. {details}")
            python = Path(result.stdout)
        elif python is None:
            executable = "Scripts/python.exe" if os.name == "nt" else "bin/python"
            python = root / ".venv" / executable
        else:
            # Keep the executable symlink so Python sees the virtual environment.
            python = root / python.expanduser()

        if not python.is_file() or not os.access(python, os.X_OK):
            raise ProjectError(f"No executable Python found at {python}. Set --python to the target interpreter.")
        return cls(root, python, timeout)

    def manage(self, command: str, *arguments: str) -> CommandResult:
        operation = " ".join((command, *arguments[:1])) if command == "sdc_agent" else command
        return _run(
            [str(self.python), "manage.py", command, "--no-color", *arguments],
            self.root,
            self.timeout,
            f"manage.py {operation}",
        )

    def manage_json(self, command: str, *arguments: str, expected: tuple[str, ...]) -> dict:
        result = self.manage(command, *arguments)
        if result.exit_code != 0:
            diagnostics = result.stderr or result.stdout
            if command == "sdc_agent" and "unknown command: 'sdc_agent'" in diagnostics.lower():
                raise ProjectError(
                    "The target project does not provide sdc_agent. Check project_status and select an initialized "
                    "SDC project with sdc_agent support."
                )
            operation = " ".join((command, *arguments[:1])) if command == "sdc_agent" else command
            raise ProjectError(f"manage.py {operation} failed (exit {result.exit_code}). {diagnostics[-2000:]}")

        decoder = json.JSONDecoder()
        for start in re.finditer(r"(?m)^[ \t]*\{", result.stdout):
            try:
                data, _ = decoder.raw_decode(result.stdout, start.end() - 1)
            except ValueError:
                continue
            if all(key in data for key in expected):
                return data
        raise ProjectError(f"manage.py {command} did not return the expected JSON. Check the target SDC version.")

    def django_check(self) -> CommandResult:
        return self.manage("check")

    def status(self) -> ProjectStatus:
        result = _run([str(self.python), "-c", _VERSION_PROBE], self.root, self.timeout, "Package version check")
        if result.exit_code != 0:
            raise ProjectError(f"Could not read package versions using {self.python}. {result.stderr or result.stdout}")
        try:
            versions = json.loads(result.stdout.splitlines()[-1])
        except (IndexError, ValueError) as exc:
            raise ProjectError(
                f"Could not read package versions using {self.python}. Check the target interpreter."
            ) from exc

        django_version = versions["Django"]
        sdc_version = versions["SimpleDomControl"]
        check = None
        initialized = None
        hint = None
        if not django_version or not sdc_version:
            initialized = False
            missing = " and ".join(name for name, version in versions.items() if not version)
            hint = f"Install {missing} in the target Python environment or choose the correct --python."
        else:
            check = self.manage("sdc_is_installed")
            diagnostics = check.stderr.lower()
            if check.exit_code == 0:
                initialized = True
            elif "sdc is not installed" in diagnostics or "unknown command: 'sdc_is_installed'" in diagnostics:
                initialized = False
                hint = "Initialize SDC from the project root using the target Python and manage.py sdc_init."
            else:
                hint = "Could not determine whether SDC is initialized. Check the management command output."

        return ProjectStatus(str(self.root), str(self.python), django_version, sdc_version, initialized, check, hint)
