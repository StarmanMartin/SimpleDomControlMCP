# SimpleDomControlMCP 0.1.0 release preparation

The initial release provides a local stdio MCP server for SDC project discovery, framework guidance, controller and model scaffolding, Django migrations, checks, tests, and production asset builds. See the [installation and client setup](../README.md#install-with-uv).

## Verification

The wheel and source distribution each installed with `uv tool install` in a clean tool environment and reported `sdc-mcp 0.1.0`. The workflow verification used the wheel, the Python MCP SDK client over stdio, a fresh Django project with the published SDC wheel, and compatible Node dependencies. The run used Linux, Python 3.13.2, Django 6.1.4, SDC 0.171.1, and Node 22.21.1.

| Scenario | Verified outcome |
|---|---|
| Scaffold a feature | Found the generated controller and model through MCP. Added a project field, generated and applied its migration, checked that SQLite had the new column, and generated the client model. |
| Add a server call | Read the controller conventions through MCP and edited the generated project pair. Jest invoked the JavaScript method against the running Django test server and verified the displayed result. |
| Diagnose a controller | Planted an incorrect URL and used the MCP finding's path, line, and suggested edit to repair it. The next check, Django and Jest test runs, and production build passed. |

The scripted client uses MCP for SDC guidance, path discovery, and management operations. Its direct file reads and edits are in the disposable target project. The run did not inspect the SDC checkout or installed SDC source. The target's regular Django and Node runtimes executed the framework as installed.

## Reproduce the release check

Build and install the wheel from the SimpleDomControlMCP checkout.

```sh
uv lock --check
uv run --locked python -m unittest discover -s tests -v
uv build
uv tool install --reinstall --python 3.13 ./dist/simpledomcontrol_mcp-0.1.0-py3-none-any.whl
sdc-mcp --version
```

In another Python environment, install `SimpleDomControl==0.171.1` and `Django==6.1.4`. Provide the `node_modules` directory of a compatible SDC project with its Node dependencies installed. Make sure the SDC Jest port 8765 is free. The script creates and removes its own Django project and SQLite databases.

```sh
uv run --locked python dev/verify_release.py \
  --server "$(uv tool dir --bin)/sdc-mcp" \
  --target-python /path/to/target-venv/bin/python \
  --node-modules /path/to/sdc-project/node_modules
```

The wheel and source distribution in `dist/` are ready for release review. Tag the reviewed `main` commit as `v0.1.0` when publishing.
