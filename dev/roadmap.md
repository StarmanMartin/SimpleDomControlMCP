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

## M6 — Fewer round trips than the agent kit

**Description**  
Make an MCP-only agent cheaper than an agent with the SDC agent kit. The coding-agent benchmark (`scripts/agent_bench/bench.py --condition mcp` in SimpleDomControl, run 2026-12-08 with 0.1.0 at `6fcf342` and SDC 0.171.1) passed all 18 runs. It cost 4.75 USD in 305 turns with 6.01 M input tokens. The final kit run set (2026-11-12) cost 3.71 USD in 174 turns with 3.38 M input tokens. The start context was the same (21.3k tokens). The difference came from 12.1 model calls per run against 7.3. Each work package below names the transcript evidence it addresses.

- **State** — Implemented; cost below the kit, turns and input tokens not yet (benchmark 2026-12-09)
- **Branch** — `m6/fewer-round-trips`
- **PR** — Pending

### Work packages

- [x] **WP6.1** Put a task playbook in the server instructions. For a broken feature, start with `sdc_check`. For a new controller or model, use `new_controller` or `new_model`. List the guidance resources with the tasks they cover, so `project_knowledge` is not needed to find them. *Evidence:* in `fix_counter`, agents grepped the project and `node_modules/sdc_client` for up to 9 turns before `sdc_check` named both bugs. All 18 runs called `project_knowledge` only to find the resource list.
- [x] **WP6.2** Return guidance together with the context. Add an option to `project_where` that includes the matching controller or model guidance. Offer the guidance as a tool as well as a resource. Make `new_controller` and `new_model` return the generated code and the next edits, as the kit's "After `new-controller`" skill section does. *Evidence:* in `controller_list`, MCP agents needed 4–5 calls before `new_controller`, and the kit agents needed one. Claude Code loaded MCP tools on demand, with 31 `ToolSearch` calls in 18 runs.
- [x] **WP6.3** Finish a model setup in one call. `new_model` accepts fields and validators. On request it generates and applies migrations to an explicit database alias and refreshes the JavaScript models. Add a matching call for model changes made after scaffolding. *Evidence:* `model_review` needed a median of 12 model calls against 4 with the kit (`new_model`, edits, `migrations_generate`, `migrations_apply`, `ToolSearch`, `sdc_make_model_js`, `sdc_check`).
- [x] **WP6.4** Cover the remaining shell fallbacks. Add tools that expose models over the MCP endpoint (`SDC_MCP`), create an API token with given privileges (optionally writing only the secret to a file), and list undocumented models and controllers (`sdc_prepare_teaching`). Where an SDC command lacks structured output, add it in SimpleDomControl and release both together. *Evidence:* `mcp_token` agents edited `settings.py` by hand and ran `sdc_tokens` in the shell 6 times. One run made 5 failed shell calls to remove a trailing newline from `mcp_token.txt`. `document` ran `sdc_prepare_teaching` in the shell 4 times.
- [x] **WP6.5** Add behaviour checks that replace ad-hoc scripts. Render a controller view as a given user and return its status and HTML. Run a controller's server method. Validate data against a model form. *Evidence:* 15 `manage.py shell` calls, mostly checking forms and data, and 3 reads of framework source. In `controller_list` run 2, turns 11–17 went to a temporary test and to reading `sdc_core` views to explain an HTTP 405.

- [x] **WP6.6** Load the playbook's tools with the session. Mark the tools the playbook starts with (`project_where`, `guidance`, `new_controller`, `new_model`, `model_finish`, `sdc_check`, `sdc_test`, `docs_missing`) with `_meta` `anthropic/alwaysLoad`, so Claude Code loads them up front instead of through `ToolSearch`. The other tools stay deferred. `docs_missing` sends its guide only in the first result of a session. *Evidence:* in the M6 run set, 21 of the 28 extra model calls against the kit did nothing but call `ToolSearch`. The second `docs_missing` call in `document` repeated the 6k-character guide.

- [x] **WP6.7** Load the tools that sessions use and defer the optional ones. A `ToolSearch` call processes the whole context (about 29k tokens), while a tool definition adds a few hundred tokens per model call. So `mcp_status` and `api_token_create` load up front, and `guidance` is deferred. The playbook marks `render_view`, `call_server_method` and `validate_form` as optional, for behaviour that `sdc_check` and `sdc_test` do not cover. *Evidence:* in the WP6.6 run set, all 14 remaining `ToolSearch` calls loaded these optional checks or the `mcp_token` tools.

**Exit criterion** — Under the same harness and permissions, an `mcp` run set (6 tasks × 3 runs) passes 18/18. Its total cost, turns and input tokens are below those of a `kit` run set made with the same SDC version and Claude Code version.

**Implementation notes** — Two work packages differ from the plan. WP6.3: `new_model` still takes only the app and the name, because the agent edits the model between scaffolding and migrating. The new `model_finish` tool replaces the four calls after the edit. WP6.4: `mcp_status` reports the runtime endpoint and names the settings file to edit. It does not edit `SDC_MCP` itself, because the settings are project code. The agent edits them with its file tools.

**Verification** — Unit tests cover the playbook, attached guidance, `model_finish` ordering and stops, token secret files, `docs_missing` parsing and the behaviour tools (18 tests in all). A stdio client against a seeded benchmark project (SDC 0.171.1) checked the following. `project_where` with guidance and `new_controller` returned code and guidance. `model_finish` generated and applied a migration after a field edit. `api_token_create` wrote a secret without a newline that the runtime endpoint accepted for `model:Book:read`. `docs_missing` listed six items. `render_view`, `call_server_method` and `validate_form` returned the expected HTML, return value and form errors.

**Benchmark (2026-12-08, SDC 0.171.1 at `eea66c6`, Claude Code 2.1.339, 6 tasks × 3 runs each, same day)** — All 54 runs passed.

| Run set | Input tokens | Output tokens | Turns | Model calls per run | Cost (USD) | Wall time per run |
|---|---|---|---|---|---|---|
| `kit` | 2.79 M | 36k | 137 | 5.8 | 3.42 | 29 s |
| `mcp`, 0.1.0 (`6fcf342`) | 6.01 M | 51k | 305 | 12.1 | 4.75 | 38 s |
| `mcp`, M6 (`ec3289d`) | 3.53 M | 33k | 199 | 7.4 | 3.65 | 27 s |

M6 cut the MCP agent's cost by 23%, its input tokens by 41% and its model calls from 12.1 to 7.4 per run. It now costs about as much as the kit run set of 2026-11-12 (3.71 USD), but still 7% more than a kit run set measured on the same day. The criterion is therefore not met. `fix_counter` and `mcp_token` were as cheap as or cheaper than the kit. The remaining gap comes from `model_review`, `server_call` and `document`. Three causes are visible in the transcripts. Every run spends its first turn on `ToolSearch` to load the MCP tools. Claude Code's Edit tool needs a Read of the file first, while kit agents edited with Python in the shell without reading. And `docs_missing` repeats its 6k-character guide on every call. Results: `projects/agents-bench/results/2026-12-08-{kit,mcp,mcp-m6}.jsonl` in SimpleDomControl.

**WP6.6 run set (2026-12-09, `4bf8d42`, 18 runs, all passed)** — 3.68 M input tokens, 34k output tokens, 197 turns, 7.2 model calls per run, 3.68 USD. This is no better than M6. Five of six tasks now start directly with the right tool, with no `ToolSearch` (`mcp_token` still loads `mcp_status` and `api_token_create`). But the 8 up-front tool definitions raised the start context from 21.3k to 23.8k tokens, which every model call pays for. The remaining 14 `ToolSearch` calls load the optional checks (`render_view`, `validate_form`, `call_server_method`, `sdc_build`). Agents use them for extra verification turns that the kit agents did not take. Per-task medians: MCP is cheaper on `mcp_token` (0.17 against 0.19 USD), level on `fix_counter` and `controller_list`, and 0.03–0.04 USD dearer on `model_review`, `server_call` and `document`.

**WP6.7 comparison (2026-12-09, `0254008`, 5 runs per task and condition on the same day, all 60 runs passed)**

| Run set (30 runs) | Input tokens | Output tokens | Turns | Model calls per run | Cost (USD) | Wall time per run |
|---|---|---|---|---|---|---|
| `kit` | 5.73 M | 68k | 267 | 7.1 | 6.22 | 31 s |
| `mcp`, WP6.7 | 5.89 M | 53k | 316 | 6.9 | 5.83 | 22 s |

The MCP agent cost 6% less than the kit agent (−0.39 USD; bootstrap 95% interval −0.72 to −0.06 USD, resampled per task). It used 22% fewer output tokens, slightly fewer model calls and 29% less wall time. It used 3% more input tokens and 18% more turns (Claude Code's `num_turns`). So the exit criterion is met for cost but not for turns and input tokens. Per task, MCP is cheaper on `fix_counter`, `mcp_token` and `document` and dearer on `controller_list`, `model_review` and `server_call` (medians 0.203 against 0.195, 0.236 against 0.197, 0.220 against 0.197 USD). The 17 `ToolSearch` calls all load the optional checks (`render_view`, `validate_form`, `call_server_method`, `sdc_build`). Results: `projects/agents-bench/results/2026-12-09-{kit-5runs,mcp-m6.7-5runs}.jsonl` in SimpleDomControl.

## M7 — Fewer turns for checking

**Description**  
Bring the MCP agent below the kit agent in turns and input tokens, not only in cost. In the WP6.7 comparison (30 runs per condition), the MCP agent was 6% cheaper, but it used 18% more turns and 3% more input tokens. In `controller_list`, `model_review` and `server_call`, about 3 of its 7–8 model calls per run do nothing but check work or load check tools. `sdc_check` and `sdc_test` already share a turn. The extra turns come from `render_view`, `call_server_method`, `validate_form` and `sdc_build` in turns of their own, plus the `ToolSearch` that loads them. The start context is also 1.3k tokens larger than the kit's (24.1k against 22.8k). Every model call pays for that.

A review of five candidate changes rejected one. Behaviour checks that take several cases per call would save no model call: agents already send parallel `validate_form` calls in one turn (1.0 of 1.2 turns in `model_review`). Telling the agent when the work is done became part of WP7.1.

- **State** — Done (design tasks); not generalized to held-out tasks, see M8
- **Branch** — `m7/fewer-check-turns`
- **PR** — Pending

### Work packages

- [x] **WP7.1** One `verify` tool for the final check, loaded up front. In one call it runs the SDC consistency check and the Django and Jest tests. It renders the controllers created or changed during the session and lists their server methods, and it reports whether an asset build is needed (by default it does not build). The result ends with a clear verdict: done, or the open findings with file, line and fix. The playbook names `verify` as the last step. `sdc_check`, `sdc_test`, `sdc_build` and the behaviour tools stay available for diagnosis. *Evidence:* about 3 checking turns per run in `controller_list`, `model_review` and `server_call`. `sdc_build` gets its own turn in every `server_call` run (1.0), although the kit agents never build and still pass. *Done:* `verify(jest, render, user)`, module `checks.py`. The server takes a snapshot of the project when it starts; `verify` renders the controllers whose view, template, client controller or style changed since then, in one probe call (`render_many`), and lists their server methods. The verdict says done or names the open problems; `build` says that no build is needed.
- [x] **WP7.2** Point every workflow result at `verify`. The results of `new_controller`, `new_model`, `model_finish` and `api_token_create` name `verify` as the only remaining step. They say when a build or behaviour check is not needed. *Evidence:* the 0.6–1.0 `ToolSearch` turns per run in these tasks load optional check tools that the task's check does not need. *Done:* the playbook ends every code change with `verify` and keeps `render_view`, `call_server_method`, `validate_form`, `sdc_test` and `sdc_build` for diagnosing failures. `new_controller`, `model_finish` and `api_token_create` name the remaining check. `sdc_test` is no longer loaded up front; `verify` is.
- [x] **WP7.3** Measure and shrink the fixed context. Measure how the up-front tool definitions and the instructions add to the start context, and whether Claude Code sends the tools' output schemas to the model. Then shorten the instructions (2.7k characters) and the descriptions of the up-front tools. A unit test caps the size of the up-front definitions so it cannot creep up again. *Evidence:* start context 24.1k against 22.8k tokens, paid on every model call. *Done:* measured with Claude Code 2.1.340 on the bench seed (a prompt-only run): no MCP 19,157 tokens; M6 server 22,560; without output schemas 22,560 (Claude Code does not send them); all tools deferred 20,555; without instructions 21,610. Shortened the instructions (2,808 to 1,114 characters), the up-front tool descriptions, and dropped the titles pydantic derives from parameter names: up-front definitions 4,653 to 2,769 characters. Start context now 21,333 tokens (−1,227; the MCP share fell from 3.4k to 2.2k). `StartContextTest` caps instructions at 1,200 and the up-front definitions at 3,000 characters.
- [x] **WP7.4** Scaffolding with fields (depends on SimpleDomControl). `new_model` accepts fields with types, limits and an optional relation, and writes the model fields, form validators and the `SdcMeta` forms. The agent then only adjusts permissions. This needs field support in `sdc_agent new-model` (SimpleDomControl), released in lockstep. *Evidence:* `model_review` spends a read turn and an edit turn (5 Edits of `models.py` and `forms.py`) on what the generator could write. The kit agent does it in one shell script. *Done:* SimpleDomControl branch `feat/new-model-fields`: `sdc_new_model` and `sdc_agent new-model` take `--field name:type[?][:arg]` (char, text, int/float with `min..max` validators, bool, date, datetime, email, fk) and `--access none|authenticated|all`; the agent kit documents both, so the kit condition gets the same generator. `new_model` passes `fields` and `access` through; on an older SDC it explains why the options fail. On the bench seed, `new_model` with three fields, `model_finish` and `verify` pass the `model_review` check without any edit. Needs the next SimpleDomControl release (lockstep).
- [x] **WP7.5** Measure with the alternating harness. Run `bench.py run --condition kit,mcp --runs 5 --transcripts` before and after the milestone. Report the differences with `summarize --reference kit`, which gives bootstrap intervals. Where possible, also run tasks that were not used to design M6 or M7, and report them separately. *Done:* the harness gained three held-out tasks (`author_books`, `book_year`, `staff_authors`; `--set`), see Verification.

**Exit criterion** — In one alternating run set with 5 runs per task, the MCP agent is below the kit agent in cost, model calls and input tokens. The upper end of the bootstrap 95% interval of the cost difference is below zero. All runs pass.

**Verification** — Exit criterion met on the design tasks; the gains do not carry over to the held-out tasks. One alternating run set on 2026-12-10: `bench.py run --condition kit,mcp --set all --runs 5 --transcripts`, 9 tasks × 5 runs × 2 conditions, Claude Code 2.1.341, 19.86 USD. SimpleDomControl ran from a local branch that merges `feat/bench-stats-metrics` (harness, held-out tasks) and `feat/new-model-fields` (WP7.4; the kit documents the same options). The MCP server ran from this branch. Results: `SimpleDomControl/projects/agents-bench/results/2026-12-10-kit-mcp-m7-all.jsonl`, with transcripts.

Difference of `mcp` to `kit` (totals; bootstrap 95% interval, runs resampled within each task):

| tasks | cost USD | input tokens | output tokens | turns | model calls per run (kit / mcp) |
|---|---|---|---|---|---|
| design (6) | −1.00 (−1.31 to −0.65), −16.2% | −17.8% (interval below 0) | −35.4% | −13.2% (−60 to −9) | 7.0 / 5.8 |
| held-out (3) | +0.28 (−0.31 to +0.84), +6.7% | +49.0% (interval above 0) | −7.2% | +36.1% (+24 to +100) | 8.9 / 13.0 |
| all (9) | −0.72 (−1.39 to −0.06), −7.0% | +10.4% | −22.6% | +6.0% | |

All design runs passed in both conditions. Held-out: `author_books` passed 3/5 (kit) and 4/5 (mcp); `book_year` and `staff_authors` passed every run. Before M7, on the design tasks (2026-12-09, Claude Code 2.1.340), MCP was 6.3% cheaper but needed 18.4% more turns and 2.8% more input tokens.

On the held-out tasks the MCP agent pays for what the server neither explains nor supports:

- `author_books` (controller with a tag argument): 25.8 model calls per run. Agents searched how `data-author-id` reaches the view and read the SDC client's sources (`sdc_view.js`, `sdc_params.js`). The kit agents had the same gap (22 median turns, 2 failures).
- `book_year` (new field on an existing model): no tool covers changing a model. Agents edit by hand, then test the forms with `manage.py shell` and `validate_form`: median 10 turns against the kit's 5.
- In `author_books`, agents of both conditions read files outside the temporary project (the SDC checkouts that the editable install points to). The benchmark does not isolate the project from its framework sources.

These three tasks now informed M8, so they no longer count as held out for it.

## M8 — Generalize beyond the design tasks

**Description**  
Make the MCP agent at least as efficient as the kit agent on tasks the server was not tuned for, without losing the M7 gains on the design tasks. In the M7 measurement, the MCP agent was 16% cheaper on the six design tasks, but on three held-out tasks it used 49% more input tokens and 36% more turns. The transcripts show two gaps: the server does not explain how a controller receives arguments from its tag, and it has no path for changing an existing model. Both cost the kit agents turns too, so the agent kit gets the same knowledge to keep the comparison fair.

- **State** — Planned
- **Branch** — Pending
- **PR** — Pending

### Work packages

- [ ] **WP8.1** New held-out tasks, first. Before any other M8 work, write three new held-out tasks in the SimpleDomControl benchmark, covering SDC features that neither the design tasks nor the M7 held-out tasks use. Candidates: navigation between controllers with arguments, a model list with search, a login-only controller, a Jest test for a controller. Commit them with their selftest before WP8.2 starts, so that M8 cannot be tuned on them. Ideally someone other than the implementer writes the prompts.
- [ ] **WP8.2** Tag arguments. The controller guidance and the `new_controller` result explain how a tag's `data-*` attributes reach the view: jQuery names them in camelCase (`data-author-id` → `authorId`); they arrive as GET parameters of the content request, or fill `%(authorId)s` placeholders in `contentUrl` when the URL pattern has them. They also explain how the client controller gets them (`onInit` parameters, `this.params`). The kit's `sdc-controller` skill gets the same section (SimpleDomControl). *Evidence:* `author_books`: 25.8 model calls per MCP run; agents of both conditions read the SDC client sources; 2 of 5 kit runs and 1 of 5 MCP runs failed.
- [ ] **WP8.3** Changing an existing model. A playbook entry for model changes: `project_where` with the model and `show_code`, edit, then `model_finish`. `model_finish` accepts optional form cases (data and whether the create and edit forms must accept it) and checks them after migrating, in the same call. Then agents need neither `manage.py shell` nor separate `validate_form` calls. *Evidence:* `book_year`: median 10 turns (MCP) against 5 (kit), 1.6 `manage.py` commands in the shell per MCP run, plus `validate_form`.
- [ ] **WP8.4** Benchmark isolation (SimpleDomControl harness). Agents must not read the framework's development checkouts: install SimpleDomControl into the benchmark projects' environment as a built wheel instead of the editable checkout, or deny reads outside the project. Record which applies in every result. *Evidence:* in `author_books`, agents of both conditions read `SimpleDomControlClient/src` and `SimpleDomControl/sdc_core` through the editable install.
- [ ] **WP8.5** Measure. One alternating run set over the design tasks, the M7 held-out tasks and the WP8.1 tasks (`--set all`, 5 runs), reported per set. The WP8.1 tasks decide the exit criterion; the M7 held-out tasks only show whether WP8.2 and WP8.3 fixed what they target.

**Exit criterion** — On the WP8.1 tasks, the MCP agent is not worse than the kit agent: the lower end of the bootstrap 95% interval of the turn difference and of the input-token difference is at most zero. On the design tasks, the upper end of the interval of the cost difference stays below zero. Every design run passes.

**Verification** — Pending.
