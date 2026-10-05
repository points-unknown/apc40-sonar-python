# configuration_and_logging

This module provides the two cross-cutting services every other part of apc40sonar relies on at startup:

- **Configuration** (`src/apc40sonar/config.py`): resolves port names and tuning options from built-in defaults, an optional `.env` file, and process environment variables into one immutable `Config` object.
- **Logging** (`src/apc40sonar/logging_setup.py`): configures a rotating file log plus a quiet console mirror, so a Cakewalk session can be diagnosed afterwards.

It is a child of [Platform Foundation](../Platform_Foundation_(Config,_Logging,_MIDI_I_O).md) and sits beside [midi_io](midi_io.md), which consumes the port names produced here. The application entry point ([app_entrypoint](../Application_Core_and_Orchestration/app_entrypoint.md)) calls `load_config` and `setup_logging` before opening any devices.

## Architecture

```mermaid
graph TD
    subgraph Sources
        D[DEFAULTS dict]
        F[.env file]
        E[process environment]
    end
    FE[find_env_file] --> F
    F --> PE[parse_env]
    D --> LC[load_config]
    PE --> LC
    E --> LC
    LC --> C[Config frozen dataclass]
    C --> MIDI[midi_io / app_entrypoint / Engine]
    C --> UI[HUD and sequencer editor settings]
    SL[setup_logging] --> FH[RotatingFileHandler logs/apc40-sonar.log]
    SL --> CH[StreamHandler stderr, WARNING+]
    GL[get_logger] --> L[apc40sonar logger]
```

## Configuration (`config.py`)

### Why a `.env` file
Port names are deliberately not hard-coded: Windows renames loopMIDI cables between reboots, re-added ports, or different virtual MIDI drivers. Names therefore live in an editable file read at startup.

### Resolution order
1. **Defaults**: the `DEFAULTS` dict (all values are strings, as if they came from a file).
2. **`.env` file**: located by `find_env_file`:
   1. path in `APC40SONAR_ENV` (if set but not a file, no file is used and there is no fallback);
   2. `./.env`;
   3. `./config/.env`.
3. **Process environment**: any key in `DEFAULTS` that is set and non-empty overrides the file, allowing one-off overrides.

An explicit `env_path` passed to `load_config` is honored; if it does not exist, it resolves to `None` (so `Config.env_path` is `None` and callers can report it).

```mermaid
sequenceDiagram
    participant Caller as __main__
    participant LC as load_config
    participant FE as find_env_file
    participant PE as parse_env
    Caller->>LC: load_config(env_path?, cwd?, environ?)
    alt env_path given
        LC->>LC: use it if is_file()
    else
        LC->>FE: search APC40SONAR_ENV, .env, config/.env
        FE-->>LC: Path or None
    end
    LC->>PE: read_text(utf-8)
    PE-->>LC: key/value dict
    LC->>LC: overlay process environment
    LC->>LC: coerce and clamp each value
    LC-->>Caller: Config (frozen)
```

### Parsing
`parse_env` is a minimal dotenv parser: blank lines and `#` comments are skipped, an `export ` prefix is stripped, single/double quotes around values are removed, and lines without `=` are ignored rather than raising (so a stray line cannot block startup).

### Coercion helpers
Every helper falls back to a default on bad input; the app never fails because of a typo in `.env`.

| Helper | Behavior |
|---|---|
| `_as_int` | `int(text, 0)`, so decimal or `0x` hex; default on error |
| `_as_float` | decimal float; default on error |
| `_as_bool` | `1/on/true/yes` → True, `0/off/false/no` → False, else default |
| `_as_pair` | `"x,y"` or a single number used for both; default if invalid |
| `_as_choice` | case-insensitive member of a tuple (e.g. `HUD_LAYOUTS`) |
| `_as_ints` | space/comma-separated ints in `[low, high]`, else `None` |
| `_as_step` / `parse_step` | playhead step `"<count> <unit>"`; see below |
| `_velocities` | exactly three values (normal, accent, soft) else the default |
| `_as_dir` | folder; relative paths resolve against the `.env` file's folder (or cwd) |

### Playhead steps
`parse_step` accepts `"1 beat"`, `"30 ticks"`, or just `"measure"` (count defaults to 1; a trailing plural `s` is accepted). Units are `measure`, `beat`, `tick`, `jog`; count must be 1–`STEP_COUNT_MAX` (48). The cap exists because each unit is one MIDI message and large counts can flood a loopMIDI cable, which then disables it. Invalid input falls back to the default step.

### Range clamping in `load_config`

| Setting | Clamp |
|---|---|
| `HUD_OPACITY` | 0.2 – 1.0 |
| `HUD_MONITOR`, `HUD_TOAST_MS` | ≥ 0 |
| `LONG_PRESS_MS` | 200 – 5000 |
| `SEQ_CHANNEL` | 1 – 16 |
| `SEQ_STEPS` | 1 – 64 |
| `SEQ_NOTES` | each 0 – 127 (else default GM drum lanes) |
| `SEQ_VELOCITIES` | each 1 – 127, exactly three |
| `SEQ_DISPLAY_LEAD_MS` | 0 – 500 |
| `C4_KNOB_STEP_LIMIT` | 1 – 15 |

### The `Config` dataclass
`Config` is `frozen=True`, so settings cannot change at runtime. Fields group as follows (see the module docstring for the full key list and defaults):

- **Ports**: `apc40_port`, `mcu_out_port`, `mcu_in_port`, `client_name`, `seq_out_port`, `clock_in_port`, `c4_out_port`, `c4_in_port`.
- **APC40 / knobs / meters / zoom**: `apc40_mode`, `knob_step_limit`, `knob_noise_threshold`, `meters`, `meter_decay_ms`, `zoom_step_units`, `zoom_idle_ms`.
- **HUD**: `hud*` fields (port, position, monitor, margin, opacity, topmost, click-through, layout, toast, LCD capture). See [hud](../Companion_UI_Windows/hud.md).
- **Transport behavior**: `cue_step`, `shift_cue_step`, `nudge_step`, `nudge_repeat_ms`, `shift_oneshot_ms`, `long_press_ms`.
- **Sequencer**: `seq_notes`, `seq_channel`, `seq_steps`, `seq_velocities`, `seq_editor`, `seq_editor_port`, `seq_dir`, `seq_display_lead_ms`. See [sequencer](../sequencer.md) and [sequencer_editor](../Companion_UI_Windows/sequencer_editor.md). `SEQ_NOTES`, `SEQ_CHANNEL` and `SEQ_STEPS` only shape a *new* pattern; once edited, `SEQ_DIR/current.json` is loaded instead.
- **C4**: `c4`, `c4_knob_step_limit`, `c4_reset_on_select`. See [c4_surface](../Control_Surface_and_DAW_Protocol_Adapters/c4_surface.md).
- **Provenance**: `env_path`, the `.env` file actually used (or `None`).

Note: several class-level defaults (e.g. `Config.seq_notes`, `Config.seq_velocities`) are reused as fallbacks inside `load_config`.

## Logging (`logging_setup.py`)

`setup_logging(log_path=logs/apc40-sonar.log, *, level=INFO, console=True)` configures the `apc40sonar` logger:

- Logger level is `DEBUG` and `propagate=False`, so handlers decide what is emitted and records do not leak to the root logger.
- Existing handlers are removed and closed first, so repeated calls replace rather than stack handlers.
- **File handler**: `RotatingFileHandler`, 1,000,000 bytes per file, 3 backups, UTF-8, at `level`. Parent directories are created automatically.
- **Console handler** (optional): `stderr`, `WARNING` and above only, keeping normal operation quiet.
- Format: `[%(asctime)s] %(levelname)s %(name)s: %(message)s` with dates as `%Y-%m-%d %H:%M:%S`.

`get_logger()` returns the same logger without reconfiguring; other modules call it to log. The run loop records port opens, the selected APC40 mode, the lightshow, and per-message handler errors. The log directory is git-ignored.

```mermaid
flowchart LR
    A[setup_logging] -->|clears old handlers| B[apc40sonar logger]
    B --> C[file: INFO+ rotating]
    B --> D[stderr: WARNING+]
    E[any module] -->|get_logger| B
```

## Usage notes

```python
from apc40sonar.config import load_config
from apc40sonar.logging_setup import setup_logging, get_logger

cfg = load_config()
setup_logging()
get_logger().info("using env file: %s", cfg.env_path)
```

- Calling `load_config()` with no arguments reads from the real environment and cwd; tests can inject `cwd` and `environ`.
- Adding a new option requires: a `DEFAULTS` entry, a `Config` field, and a coercion line in `load_config` (with clamping where relevant), plus documenting the key in the module docstring.
- Because bad values silently fall back to defaults, check the log or `Config.env_path` (reported by the app) when a setting seems ignored.
