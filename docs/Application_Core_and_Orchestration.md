# Application Core and Orchestration

## Purpose

This module is the runtime core of **apc40sonar**, a control-surface engine that connects an Akai APC40 (original) to Cakewalk by BandLab through a Mackie Control (MCU) bridge. It has two parts:

- **[app_entrypoint](Application_Core_and_Orchestration/app_entrypoint.md)** covers `__main__.py` and `engine.py`.
  - `__main__.py` parses CLI flags and opens the MIDI ports. It builds the `Engine` and runs the 20 ms polling loop. It also manages the HUD and sequencer-editor child processes.
  - `Engine` translates APC40 input into MCU messages and renders MCU feedback onto the APC40. It handles C4 plug-in control, the step-sequencer UI and the HUD state. It owns no ports and communicates through callables.
- **[build_config](Application_Core_and_Orchestration/build_config.md)** covers `pyproject.toml`. This is the package manifest. It declares the dependencies (`python-rtmidi`, `pyyaml`) and the `apc40sonar` console script. It also sets the `uv_build` backend, Python 3.14 or newer, and the pytest configuration. It has no runtime logic.

## Architecture

```mermaid
graph TD
    PP[build_config<br/>pyproject.toml] -->|installs console script| Main["app_entrypoint<br/>__main__.main / _run"]
    Main --> Ports[MIDI ports<br/>APC40, MCU, C4, SEQ, CLOCK]
    Main --> Eng[Engine]
    Main --> Hud[_Hud]
    Main --> Ed[_SeqEditor]
    Ports -->|_drain| Eng
    Eng --> APC[APC40 output]
    Eng --> MCU[MCU output]
    Eng --> C4[C4 output]
    Eng --> Seq[Sequencer]
    Hud -->|UDP| HudProc[HUD window]
    Ed -->|UDP| EdProc[Sequencer editor window]
```

### Run loop

```mermaid
sequenceDiagram
    participant L as _run loop
    participant E as Engine
    participant H as HUD / Editor
    loop every 20 ms
        L->>E: drain APC40, MCU and C4 input
        L->>E: tick()
        L->>H: hud.update / editor.update
    end
```

Handler exceptions are logged and skipped. A HUD or editor failure disables only that helper, so MIDI keeps running.

## Related module documentation

- [app_entrypoint](Application_Core_and_Orchestration/app_entrypoint.md): the CLI, startup, run loop and `Engine`.
- [build_config](Application_Core_and_Orchestration/build_config.md): packaging, dependencies, entry point and test configuration.

This module depends on the following modules:

- Platform Foundation (Config, Logging, MIDI I/O): configuration, logging and MIDI port access.
- Control Surface and DAW Protocol Adapters: the APC40, MCU and C4 protocols.
- Sequencer: the step-sequencer model and clock.
- Companion UI Windows: the HUD and sequencer editor child processes.