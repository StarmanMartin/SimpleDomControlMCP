"""verify: the final check of a change in one call (WP7.1)."""

from dataclasses import dataclass
from typing import Any

from .behaviour import _URL_PARAM, _probe
from .project import Project, ProjectError
from .verification import CheckResult, VerificationResult, check, test
from .workflows import _snapshot

NO_BUILD = ("No asset build is needed for these checks: Jest runs the sources. Run sdc_build only before serving "
            "the app in a browser or when a task asks for built assets.")


@dataclass(frozen=True)
class VerifyResult:
    done: bool
    verdict: str
    check: CheckResult
    tests: VerificationResult | None
    controllers: list[dict[str, Any]]
    changed_files: list[str]
    build: str
    next_steps: list[str]


class Session:
    """What the project looked like when the MCP session started, to find the files the session changed."""

    def __init__(self, project: Project):
        self.project = project
        self.baseline = _snapshot(project.root)

    def changed_files(self) -> list[str]:
        now = _snapshot(self.project.root)
        return sorted(path for path in now.keys() | self.baseline.keys() if now.get(path) != self.baseline.get(path))


def _changed_controllers(project: Project, changed: set[str]) -> list[dict]:
    """The project's controllers whose view, template, client controller or style changed (tag and URL)."""
    if not changed:
        return []
    data = project.manage_json("sdc_agent", "overview", "--json", expected=("controllers",))
    tags = [item["tag"] for item in data["controllers"] if item.get("editable")]
    if not tags:
        return []
    from .discovery import where

    found = where(project, tags, False)["controllers"]
    # A URL with parameters (<int:pk>) cannot be rendered without arguments; render_view takes them.
    urls = {item["tag"]: item.get("url") for item in data["controllers"]
            if item.get("url") and not _URL_PARAM.search(item["url"])}
    result = []
    for item in found:
        paths = {item.get(key) for key in ("view_file", "template", "js", "scss")} - {None}
        if paths & changed and urls.get(item["tag"]):
            result.append({"tag": item["tag"], "url": urls[item["tag"]]})
    return result


def verify(project: Project, session: Session, jest: bool, render: bool, user: str | None) -> VerifyResult:
    report = check(project, False)
    tests = test(project, "all" if jest else "django", [])
    changed = session.changed_files()
    controllers = []
    if render:
        targets = _changed_controllers(project, set(changed))
        if targets:
            controllers = _probe(project, "render_many", {"items": targets, "user": user})["controllers"]

    problems = []
    if not report.ok:
        problems.append(f"{len(report.findings)} sdc_check finding(s)")
    failed = [run.name for run in tests.runs if run.status == "failed"]
    skipped = [run.name for run in tests.runs if run.status == "skipped"]
    expected = ("test-python", "test-js") if jest else ("test-python",)
    missing = [name for name in expected if not any(run.name == name for run in tests.runs)]
    if failed:
        problems.append(f"failed: {', '.join(failed)}")
    if missing:
        problems.append(f"no result for: {', '.join(missing)}")
    elif tests.exit_code != 0 and not failed and not skipped:
        problems.append(f"the test command exited with {tests.exit_code}")
    broken = [c["tag"] for c in controllers if c.get("error") or not 200 <= c.get("status", 0) < 400]
    if broken:
        problems.append(f"controllers that do not render: {', '.join(broken)}")
    done = not problems
    if done:
        verdict = "Done: SDC check clean, tests passed" + (f", {len(controllers)} changed controller(s) render"
                                                           if controllers else "") + "."
        if skipped:
            verdict += f" Not run: {', '.join(skipped)}."
        next_steps = ["Nothing else to verify. Finish the task."]
    else:
        verdict = "Not done: " + "; ".join(problems) + "."
        next_steps = ["Fix the sdc_check findings (file, line and fix are given)." if not report.ok else "",
                      "Read the failed runs' details and logs and the test diagnostics."
                      if failed or missing or (tests.exit_code != 0 and not skipped) else "",
                      "Use render_view on the controllers that do not render for the full response." if broken else "",
                      "Pass user (a username) to verify to render controllers that need a login."
                      if user is None and any(c.get("status") in (401, 403) for c in controllers) else "",
                      "Then call verify again."]
        next_steps = [step for step in next_steps if step]
    return VerifyResult(done, verdict, report, tests, controllers, changed[:50], NO_BUILD, next_steps)
