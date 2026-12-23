# SimpleDomControlMCP

SimpleDomControlMCP is a local Python MCP server for developing an existing Django project built with SimpleDomControl (SDC). The [roadmap](dev/roadmap.md) tracks the planned workflows.

## Install with uv

Use Python 3.13 or newer for the MCP server. Version 0.1.0 was verified on Linux with Python 3.13, Django 6.1.4, and SimpleDomControl 0.171.1. Version 0.171.2 adds the tools of [M6](dev/roadmap.md) and was tested over stdio against SimpleDomControl 0.171.1. Version 0.172.0 adds the tools of [M7](dev/roadmap.md) (`verify`; `new_model` with `fields` and `access`, which needs SimpleDomControl 0.172.0). Version 0.173.0 returns the `send_progress` values of `call_server_method` and accepts library controllers as `new_controller` mixins (both need SimpleDomControl 0.173.0). Version 0.174.0 has no new tools; its `sdc://guidance/models` and `api-mcp` guidance shows the `__ne` (not equal) filter lookup when the target has SimpleDomControl 0.174.0. Version 0.175.0 has no new tools; with SimpleDomControl 0.175.0 in the target, `new_model` generates `objects = SdcManager()` and `sdc://guidance/models` explains `update(..., sdc_notify=True)`, which notifies open pages (run `sdc_agent kit update` in projects with an older agent kit). From 0.171.2 on, the server's version follows SimpleDomControl's. Discovery, scaffolding, and SDC verification tools require the target's `sdc_agent` command. Framework guidance uses the target's SDC agent kit. Node dependencies are needed in the target project for Jest and asset builds.

Install from the 0.175.1 wheel. If you have the checkout, build the wheel with `uv build` first and use the file in `dist/`.

```sh
uv tool install --python 3.13 /path/to/simpledomcontrol_mcp-0.175.1-py3-none-any.whl
sdc-mcp --version
```

Use `uv tool dir --bin` to find the executable if it is outside your shell or MCP client's PATH. [uv tool installation guide](https://docs.astral.sh/uv/guides/tools/)

## Connect a project

The target Django project needs its own Python environment with its dependencies already installed. Point `--project` at the directory containing its `manage.py`. Configure your MCP client to launch the installed server over stdio. This example uses a target project with a `.venv` in its root. Substitute your absolute paths.

```json
{
  "mcpServers": {
    "sdc-dev": {
      "command": "/path/to/uv-tool-bin/sdc-mcp",
      "args": ["--project", "/path/to/django-project"]
    }
  }
}
```

For a uv-managed Django project, add `--uv` to the server arguments. The server asks uv to select the target interpreter without syncing dependencies. For a virtual environment stored elsewhere, add `--python /path/to/venv/bin/python`. Increase `--timeout` if project startup or verification commands need more than 30 seconds. Once connected, call `project_status` and `project_knowledge` to check the project's installation and available commands.

The server runs the target Django code with the permissions of the MCP client. Use a project you trust.

### Run from a checkout

From the SimpleDomControlMCP checkout, run `uv sync --locked`. Use this launch configuration to run the checkout over stdio.

```json
{
  "mcpServers": {
    "sdc-dev": {
      "command": "uv",
      "args": [
        "run", "--locked", "--project", "/path/to/SimpleDomControlMCP",
        "sdc-mcp", "--project", "/path/to/django-project"
      ]
    }
  }
}
```

## Available tools

| Tool | Purpose |
|---|---|
| `project_status` | Report the target interpreter, its installed Django and SDC package versions, and the result of `manage.py sdc_is_installed`. |
| `django_check` | Run `manage.py check` and return its exit code, stdout, and stderr. |
| `project_overview` | Discover apps with registered controllers or SdcModels. Filter by Django app label and optionally include installed app metadata. |
| `project_where` | Find project-relative paths for one or more controller tags or model names. Set `show_code` to include excerpts from project files and `guidance` to include the matching SDC conventions. |
| `guidance` | Read the SDC guidance for a topic, the same text as the `sdc://guidance/<topic>` resource. |
| `project_knowledge` | See the target's SDC management commands and discover framework guidance and app skill resources. |
| `project_describe` | Read details about a named view, controller, or model from existing structured teaching data. |
| `new_controller` | Scaffold the view, route, template, client controller, and test using `sdc_agent new-controller`. The result includes the generated code and the controller guidance. |
| `new_model` | Scaffold an SdcModel, forms, and templates using `sdc_agent new-model`. `fields` (for example `["book:fk:Book", "rating:int:1..5", "comment:text?"]`) and `access` (`none`, `authenticated`, `all`) generate the model fields and the `is_authorised` rule; they need SimpleDomControl 0.172.0 or newer. From 0.175.0 on, the model also gets `objects = SdcManager()`. The result includes the generated code and the model guidance. |
| `model_finish` | After editing models, generate and apply the app's migrations to an explicit database alias, refresh the client models, and run `sdc_check`. |
| `sdc_init` | Initialize SDC in Django with `sdc_core` registered in `INSTALLED_APPS`. Set `update` for an existing SDC setup. |
| `sdc_make_model_js` | Refresh generated JavaScript model classes after schema changes. |
| `sdc_update_url` | Regenerate client controller URLs after Django routes change. |
| `sdc_update_links` | Refresh SDC asset, test, and template links and organizer imports. |
| `migrations_generate` | Generate migration files with `makemigrations`. Use `dry_run: true` to preview. |
| `migrations_status` | List applied and pending migrations with `showmigrations` for a database alias. |
| `migrations_apply` | Apply pending migrations with `migrate` to an explicit database alias. Django may also apply migration dependencies. |
| `verify` | The final check of a change in one call: `sdc_check`, the Django and Jest tests, and a render of every controller whose files changed since the server started, with its server methods. `done` and `verdict` say whether anything is left; no asset build is needed. |
| `sdc_check` | Run `sdc_agent check --json` and return findings with project-relative paths, line numbers, and suggested fixes. |
| `sdc_test` | Run `sdc_agent test` with `mode` set to `django`, `jest`, or `all`. Pass positional labels or paths in `targets` when selecting a single suite. |
| `sdc_build` | Run the production asset build with `sdc_agent build` and return its summary, errors, and log path. |
| `render_view` | Render a controller's server view as a given user and return the status and HTML. |
| `call_server_method` | Run a server method of a controller's view over the HTTP fallback, with the view's access rules. A method that writes data changes the project database. Returns the method's `send_progress` values as `progress` (SimpleDomControl 0.173+; at most the first and last 10). |
| `validate_form` | Validate data against an SdcModel's create or edit form without saving. |
| `mcp_status` | Report whether the runtime MCP endpoint is enabled, which models it exposes, and the settings file that holds `SDC_MCP`. |
| `api_token_create` | Create an API token with `sdc_tokens create`. With `secret_file`, write only the secret to a project file and leave it out of the result. |
| `docs_missing` | List undocumented models, controllers, and button actions with file and line, plus SDC's guide on how to document them. |

## Discover and understand an SDC feature

1. Call `project_status` and check that `sdc_initialized` is true. Call `project_knowledge` to see whether the target supplies `sdc_agent`.
2. Call `project_overview` to find the controller tag and model name. Pass them to `project_where`, for example `{"names": ["book-edit", "Book"], "show_code": true}`. Discovery uses `sdc_agent overview` and `sdc_agent where`.
3. Read the corresponding `sdc://guidance/controllers`, `sdc://guidance/models`, or `sdc://guidance/navigation` resource. These resources use the target environment's SDC agent kit. The kit is required for framework guidance.
4. Read the app URI from `project_knowledge` for descriptions from its `SDC_SKILL.json`. Read `sdc://knowledge/project` for existing project teaching data or Markdown. The app resources identify their source and entries that lack descriptions.
5. Read `sdc://guidance/testing` for SDC test and build guidance. Finish every change with `verify`. Use `sdc_check`, `sdc_test`, `sdc_build`, and `django_check` (Django's own checks) to diagnose a failure.

## Scaffold a feature

1. Call `new_controller` with `{"app": "library", "name": "review_list"}` or `new_model` with `{"app": "library", "name": "BookReview", "fields": ["book:fk:Book", "rating:int:1..5"], "access": "all"}`. The result lists the generated files with their code and includes the matching guidance.
2. Edit the generated files. For a model, adjust what `fields` and `access` did not generate, then call `model_finish` with the app and the database alias to generate and apply migrations, refresh the client models, and run `sdc_check`.
3. Call `verify`. When its verdict is not done, use `render_view`, `call_server_method`, or `validate_form` to diagnose the failure.

For step-by-step control, use `migrations_generate`, `migrations_status`, `migrations_apply`, and `sdc_make_model_js` instead of `model_finish`.

File-changing tools report the paths created, changed, or removed during the command. If `ok` is false, review the diagnostics and any reported changes before retrying. SDC generators can write files before failing. `sdc_init` can rewrite integration files, including ASGI. Its `replace_existing` option controls the answers to overwrite prompts.

## Read verification results

- `sdc_check` returns findings even when the command exits nonzero. Set `strict: true` to fail on missing documentation.
- Inspect `runs` from `sdc_test` and `sdc_build` for `passed`, `failed`, or `skipped`. A skipped suite leaves `ok` false even if the command exits zero. Failure details and project-relative log paths are included when available.
- Jest and builds need the project's Node dependencies. Jest uses SDC's test database and local server. If the test server reports an occupied port, resolve the conflict before retrying. Configure a longer server `--timeout` for test runs or builds that take more than 30 seconds.
