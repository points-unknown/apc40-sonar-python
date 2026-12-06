# build_config

The `build_config` module is the project manifest, `pyproject.toml`, for the `apc40sonar` package. It defines the package metadata, the runtime dependencies, the console-script entry point, the build backend, the dev dependency group and the pytest configuration. It contains no runtime logic. It determines how the code in [app_entrypoint](app_entrypoint.md) is installed, launched and tested.

Source: `pyproject.toml` (core components `pyproject.toml::apc40sonar` and `pyproject.toml::pyproject.toml`).

## Contents of the manifest

| Section | Key settings | Purpose |
|---|---|---|
| `[project]` | `name = "apc40sonar"`, `version = "0.1.0"`, `readme = "README.md"`, `requires-python = ">=3.14"` | Package identity. The description is still the template placeholder ("Add your description here"). |
| `[project] dependencies` | `python-rtmidi>=1.5.8`, `pyyaml>=6.0.3` | Runtime dependencies. |
| `[project.scripts]` | `apc40sonar = "apc40sonar:main"` | Console command. |
| `[build-system]` | `requires = ["uv_build>=0.12.13,<0.13.0"]`, `build-backend = "uv_build"` | Build backend. |
| `[dependency-groups]` | `dev = ["pytest>=9.1.1"]` | Test tooling. |
| `[tool.pytest.ini_options]` | `pythonpath = ["src"]`, `testpaths = ["tests"]` | Test discovery. |

## Architecture

```mermaid
graph TD
    PP[pyproject.toml] --> META[Project metadata<br/>name, version, Python >= 3.14]
    PP --> DEPS[Runtime dependencies]
    PP --> SCRIPT[Console script<br/>apc40sonar]
    PP --> BUILD[Build system<br/>uv_build]
    PP --> DEV[Dev group: pytest]
    PP --> PYT[pytest config]

    DEPS --> RTMIDI[python-rtmidi]
    DEPS --> YAML[pyyaml]

    SCRIPT --> MAIN["apc40sonar:main<br/>(package export)"]
    MAIN --> CLI[__main__.py<br/>build_parser / main]
    PYT --> SRC[src/ layout]
    PYT --> TESTS[tests/]
```

## Component details

### Runtime dependencies
- **python-rtmidi** supplies the MIDI port access used by the MIDI I/O layer. See [midi_io](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md).
- **pyyaml** is declared as a runtime dependency. Its use is not visible from the manifest. Likely candidates are settings and sequencer pattern or map files. See [configuration_and_logging](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md) and [sequencer](../sequencer.md).

### Entry point
`apc40sonar = "apc40sonar:main"` installs an `apc40sonar` executable. It resolves `main` from the top-level `apc40sonar` package, so `src/apc40sonar/__init__.py` must re-export `main`. The CLI logic itself is in `src/apc40sonar/__main__.py` (`build_parser`, `main`). The same code also runs with `python -m apc40sonar`. See [app_entrypoint](app_entrypoint.md) for startup and orchestration, and the parent [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md).

### Build system
The project uses `uv_build`, pinned to `>=0.12.13,<0.13.0`. It uses the standard `src/` layout, with the package at `src/apc40sonar`. `requires-python = ">=3.14"` is a strict interpreter requirement, so environments must provide Python 3.14 or newer.

### Testing
`pythonpath = ["src"]` lets pytest import `apc40sonar` straight from the source tree without installing it. Tests are collected from `tests/`. The `dev` dependency group provides `pytest>=9.1.1`.

## Workflow

```mermaid
flowchart LR
    A[uv sync] -->|reads| P[pyproject.toml]
    P --> B[Install runtime deps<br/>python-rtmidi, pyyaml]
    P --> C[Install dev group<br/>pytest]
    A --> D[Build/install package<br/>via uv_build]
    D --> E[apc40sonar command]
    E --> F[apc40sonar:main]
    C --> G[pytest<br/>src on path, tests/]
```

Typical commands (assuming `uv` is used, as the build backend suggests):
- `uv sync` installs dependencies, including the dev group, and the package.
- `uv run apc40sonar` runs the application.
- `uv run pytest` runs the tests.

## Maintenance notes
- Replace the placeholder `description`.
- If the entry-point target moves, update `[project.scripts]` together with the package exports.
- The `uv_build` upper bound (`<0.13.0`) must be raised deliberately when upgrading `uv`.
- Add any new runtime dependency to `dependencies`, and any new test tooling to the `dev` group.
