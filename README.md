# SimpleDomControlMCP

SimpleDomControlMCP is a local Python MCP server for developing an existing Django project built with SimpleDomControl (SDC). The [roadmap](dev/roadmap.md) tracks the planned workflows.

## Connect a project

From this directory, run `uv sync --locked` to install the MCP server. The target Django project needs its own environment with its dependencies already installed. Point `--project` at the directory containing its `manage.py`.

Configure your MCP client to launch the server over stdio. This example uses a target project with a `.venv` in its root. Substitute your absolute paths.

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

For a uv-managed Django project, add `--uv` to the server arguments. The server asks uv to select the target interpreter without syncing dependencies. For a virtual environment stored elsewhere, add `--python /path/to/venv/bin/python`. Increase `--timeout` if project startup needs more than 30 seconds.

The server runs the target project's Django code with the permissions of the MCP client. Use a project you trust.

## Available tools

| Tool | Purpose |
|---|---|
| `project_status` | Report the target interpreter, its installed Django and SDC package versions, and the result of `manage.py sdc_is_installed`. |
| `django_check` | Run `manage.py check` and return its exit code, stdout, and stderr. |
| `project_overview` | Discover apps with registered controllers or SdcModels. Filter by Django app label and optionally include installed app metadata. |
| `project_where` | Find project-relative paths for one or more controller tags or model names. Set `show_code` to include excerpts from project files. |
| `project_knowledge` | See the target's SDC management commands and discover framework guidance and app skill resources. |
| `project_describe` | Read details about a named view, controller, or model from existing structured teaching data. |

## Discover and understand an SDC feature

1. Call `project_status` and check that `sdc_initialized` is true. Call `project_knowledge` to see whether the target supplies `sdc_agent`.
2. Call `project_overview` to find the controller tag and model name. Pass them to `project_where`, for example `{"names": ["book-edit", "Book"], "show_code": true}`. Discovery uses `sdc_agent overview` and `sdc_agent where`.
3. Read the corresponding `sdc://guidance/controllers`, `sdc://guidance/models`, or `sdc://guidance/navigation` resource. These resources use the target environment's SDC agent kit. The kit is required for framework guidance.
4. Read the app URI from `project_knowledge` for descriptions from its `SDC_SKILL.json`. Read `sdc://knowledge/project` for existing project teaching data or Markdown. The app resources identify their source and entries that lack descriptions.
5. Read `sdc://guidance/testing` for the SDC checks, Django and Jest test workflows, and asset builds. Use `django_check` for Django's checks.
