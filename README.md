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

Call `project_status` first and check that `sdc_initialized` is true. Then call `django_check` and inspect the exit code and diagnostics. Both tools use the selected target interpreter and run from the target project directory.
