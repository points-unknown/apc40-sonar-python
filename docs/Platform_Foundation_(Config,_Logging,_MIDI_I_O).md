# Platform Foundation (Config, Logging, MIDI I/O)

## Purpose

This module holds the startup services that the rest of apc40sonar depends on. It does three things:

- **Configuration:** It merges built-in defaults, an optional `.env` file and process environment variables into one immutable `Config` object. Port names and tuning options live in an editable file because Windows and loopMIDI can rename ports between reboots. Bad values fall back to defaults and never block startup.
- **Logging:** It sets up a rotating file log (`logs/apc40-sonar.log`) and a quiet stderr mirror that shows warnings and above. This lets a Cakewalk session be diagnosed afterwards.
- **MIDI I/O:** It is the only place that imports `python-rtmidi`. It resolves configured port *names* to indices at open time, because Windows port indices are not stable. It then opens input and output ports.

The application entry point ([app_entrypoint](Application_Core_and_Orchestration/app_entrypoint.md)) calls `load_config` and `setup_logging` first. It then opens devices through `midi_io`. The adapters in Control_Surface_and_DAW_Protocol_Adapters use the opened port handles. The HUD, sequencer and sequencer editor read their settings from `Config`.

## Architecture

```mermaid
graph TD
    subgraph Platform_Foundation
        CFG[config.py<br/>load_config / Config]
        LOG[logging_setup.py<br/>setup_logging / get_logger]
        MIDI[midi_io.py<br/>open_input / open_output / list_ports]
    end
    ENV[.env file + process environment] --> CFG
    CFG -->|port names| MIDI
    MIDI --> RT[python-rtmidi / WinMM]
    MAIN[app_entrypoint] --> CFG
    MAIN --> LOG
    MAIN --> MIDI
    CFG -->|settings| UI[HUD, sequencer, C4, APC40 adapters]
    LOG -->|shared logger| UI
    MIDI -->|open ports| ADAPTERS[Control surface and DAW protocol adapters]
```

### Startup flow

```mermaid
sequenceDiagram
    participant Main as __main__
    participant Cfg as config
    participant Log as logging_setup
    participant Io as midi_io
    participant Dev as APC40 / loopMIDI ports
    Main->>Cfg: load_config()
    Cfg-->>Main: frozen Config
    Main->>Log: setup_logging()
    Main->>Io: open_input / open_output(name from Config)
    Io->>Io: resolve_index (exact, then unique substring)
    Io->>Dev: open_port(index)
    Io-->>Main: rtmidi handles, or LookupError listing available ports
```

## Core components

| Component | Source | Documentation |
|---|---|---|
| Configuration and logging | `config.py`, `logging_setup.py` | [configuration_and_logging](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md) |
| MIDI I/O | `midi_io.py` | [midi_io](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md) |

- **[configuration_and_logging](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md)** covers:
  - the resolution order (defaults, then `.env`, then environment);
  - the coercion and clamping helpers;
  - playhead step parsing;
  - the `Config` fields;
  - the rotating log setup.
- **[midi_io](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md)** covers:
  - the port topology (the physical APC40 plus the loopMIDI cables to Cakewalk);
  - `strip_index` and `resolve_index` name matching;
  - the `open_*` helpers, which leave SysEx, timing and active-sense messages ignored unless a caller opts in;
  - the `list_ports` and `print_ports` diagnostics.

## Key design points

- Configuration is immutable (`frozen=True`) and fails soft. Every invalid setting falls back to its default.
- Port names are matched case-insensitively and ignore WinMM's index suffix. A missing or ambiguous port raises `LookupError`, and the message lists the available ports.
- Logging is configured once on the `apc40sonar` logger. Other modules call `get_logger()` and never reconfigure it.
- All `rtmidi` imports stay in `midi_io.py`, so the rest of the code is independent of the MIDI backend.