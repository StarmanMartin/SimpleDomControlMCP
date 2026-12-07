# SimpleDomControlMCP roadmap

## Goal

Give an agent everything it needs to develop and maintain a Django project built with SimpleDomControl (SDC). The agent starts with the task and the MCP connection. Through MCP it discovers how SDC works, inspects the target project, runs SDC workflows, and learns how to verify its changes. It may read and edit the target project's code. Framework checkout access and prior SDC knowledge are unnecessary for the supported workflows.

Build a standalone Python MCP server managed with `uv`. Start with local stdio and one explicitly configured Django project per session. Execute Django management commands through the target project's Python environment so the server uses that project's installed SDC version. For a uv-managed target, the equivalent is `uv run python manage.py …` from the target project root. The existing `/sdc_mcp/` endpoint serves runtime app data and actions. This roadmap covers the local development workflow.

Branch names below are proposed. Record the PR link and update the state as each milestone progresses.

## M1 — Python package and project connection

**Description**  
Start the MCP server with uv and connect it to an existing SDC project.

**State** — Implemented and verified locally  
**Branch** — `main`  
**PR** — Initial commit on `main`

### Work packages

- [x] **WP1.1** Create a Python 3.13+ package with `pyproject.toml`, the Python MCP SDK, and a reproducible `uv.lock`. Add a console entry point and verify that an MCP client can initialize it over stdio.
- [x] **WP1.2** Configure the target project root and its Python launcher at startup. Verify that `manage.py` exists and report the installed SDC version and whether SDC is initialized. Support uv-managed targets and targets with a configured virtual environment.
- [x] **WP1.3** Add a management-command runner with fixed argument mappings, non-interactive input, timeouts, and separate output for protocol messages and diagnostics. Keep command calls scoped to the configured project and return actionable errors for invalid configuration or missing dependencies.

**Exit criterion** — An MCP client started with uv can connect to an existing project and report its SDC setup.

**Verification** — The MCP client initialized over stdio and ran `sdc_is_installed` and `check` successfully against both the generated example project and the framework demo project. A disposable copy of the example verified `--uv` interpreter selection. Additional checks covered nonzero command exits, stderr capture, closed stdin, and timeouts. The package built as a wheel and source distribution.

## M2 — Project discovery and SDC guidance

**Description**  
Give the agent enough context to choose the next action and locate the relevant project files.

- **State** — Implemented and verified locally
- **Branch** — `m2/project-discovery-and-guidance`
- **PR** — [#1](https://github.com/StarmanMartin/SimpleDomControlMCP/pull/1)

### Work packages

- [x] **WP2.1** Wrap `sdc_agent overview --json` and `sdc_agent where … --json` for app, controller, and model discovery. Return concise summaries, project-relative paths for editable files, and optional project code excerpts through `where --show`.
- [x] **WP2.2** Expose task-focused MCP resources derived from the version-matched SDC agent kit. Cover controller pairs, events, server calls, navigation, model forms and permissions, migrations, tests, and build conventions. Give each resource an example and links to the next relevant tool or resource.
- [x] **WP2.3** Surface available app-specific descriptions from `SDC_SKILL.json` and existing teaching artifacts, along with their provenance and any missing documentation. Show which commands and workflows the target SDC version supports.

**Exit criterion** — An agent can identify a controller and its model, find their editable files, and explain how to change and verify them using MCP-provided information.

**Verification** — An MCP-only client workflow found `<book-edit>` and `Book` in a disposable Django project backed by the published SDC 0.171.1 wheel. The client retrieved their editable files, supplied controller and model conventions from the agent kit, and identified the SDC verification commands. It also read app and project teaching data and ran Django checks. A plain Django project reported that SDC discovery was unavailable.

## M3 — Controller and model workflows

**Description**  
Let the agent create and update SDC features through the same generators and management commands a project maintainer uses.

- **State** — Implemented and verified locally
- **Branch** — `m3/controller-and-model-workflows`
- **PR** — [#2](https://github.com/StarmanMartin/SimpleDomControlMCP/pull/2)

### Work packages

- [x] **WP3.1** Provide typed tools for `sdc_agent new-controller` and `sdc_agent new-model`, which delegate to `sdc_cc` and `sdc_new_model`. Return generated and changed files, relevant conventions, and the next verification steps.
- [x] **WP3.2** Provide dedicated tools for `sdc_init`, `sdc_make_model_js`, `sdc_update_url`, and `sdc_update_links`. Explain when to use each command and report which project artifacts it affects.
- [x] **WP3.3** Expose Django migration generation and status. Make applying migrations a separate operation with the target database identified. Report collisions and partial generator failures with the affected paths and recovery steps.

**Exit criterion** — An agent can scaffold a model and controller, complete their project-specific code using MCP guidance, and prepare migrations with URLs, the organizer, and generated client artifacts in sync.

**Verification** — A stdio client initialized a disposable Django project, scaffolded a controller and model, and verified the URL, organizer, links, and generated JavaScript model. A migration for the model's added field was previewed, generated, and applied to a secondary SQLite alias while the default database still showed it as pending. Checks covered duplicate scaffold requests, partial file changes after a timeout, and the required database alias.

## M4 — Checks, tests, and build feedback

**Description**  
Help the agent verify its changes, understand failures, and retry the relevant check.

- **State** — Implemented and verified locally
- **Branch** — `m4/verification-workflows`
- **PR** — [#3](https://github.com/StarmanMartin/SimpleDomControlMCP/pull/3)

### Work packages

- [x] **WP4.1** Wrap `sdc_agent check --json` and preserve structured findings even when the command exits nonzero. Return the file, line, and suggested fix where available.
- [x] **WP4.2** Wrap `sdc_agent test` and `sdc_agent build` for Django tests, app Jest tests, and asset builds. Return concise summaries, project-local log references, and recovery guidance for missing Node dependencies or a busy Jest server port.
- [x] **WP4.3** Test the MCP tool contracts against a disposable SDC project. Cover successful calls, unsupported commands, failed checks, timeouts, and command output that includes warnings.

**Exit criterion** — An agent can locate and fix a planted controller problem, rerun the affected tests, and verify that the assets build.

**Verification** — A stdio client found a planted controller URL mismatch from its path, line, and suggested fix. It received details and log paths for failing Django and Jest tests and a Webpack syntax error. After the fixes, the check, tests, and production build passed. Separate checks covered strict documentation checks, skipped suites, an occupied Jest port, missing `sdc_agent`, timeouts, and warnings alongside JSON findings.

## M5 — Agent evaluation and initial release

**Description**  
Verify the end-to-end workflows with a real MCP client and package the first usable release.

- **State** — Workflows verified and release artifacts prepared locally
- **Branch** — `m5/agent-evaluation-and-release`
- **PR** — Pending

### Work packages

- [x] **WP5.1** Exercise feature scaffolding, adding a server call, and diagnosing a broken controller using a real MCP client in a fresh SDC project. Obtain SDC guidance through MCP without inspecting the framework source.
- [x] **WP5.2** Verify outcomes with project assertions and tests. Record a repeatable stdio run and review the tool results for missing guidance or management operations.
- [x] **WP5.3** Document uv installation, MCP client configuration, tested SDC versions, and available workflows. Verify that the built package launches from a clean environment before tagging the first release.

**Exit criterion** — Each evaluation task passes its project checks using MCP as the source for SDC knowledge and management operations. The wheel installs with uv and connects to a target project from the setup guide.

**Verification** — The 0.1.0 wheel installed in an isolated uv tool environment. A scripted MCP client used it to discover project files, scaffold a feature, verify a live server call, and repair a controller URL using the reported fix. The repaired project passed SDC checks, Django and Jest tests, and the production build. See the [release preparation and reproduction steps](release.md).
