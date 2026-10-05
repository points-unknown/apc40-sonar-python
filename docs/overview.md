# apc40sonar overview

## Purpose

**apc40sonar** is a Python control-surface engine. It connects an Akai APC40 (original) to Cakewalk by BandLab (SONAR) through virtual MIDI cables (loopMIDI on Windows). To Cakewalk it looks like a Mackie Control (MCU) surface. It also looks like a Mackie C4 surface, which puts plug-in parameters on the Device knobs. The app has three main parts:

- **Surface bridge.** It turns APC40 buttons, faders and knobs into MCU messages. It draws Cakewalk's feedback (LEDs, rings, meters) back onto the APC40.
- **Step sequencer.** It follows Cakewalk's MIDI Clock and plays patterns. It can import patterns from Sonar's clipboard and export them as Standard MIDI Files.
- **Companion windows.** A HUD and a sequencer editor run as separate tkinter processes. A slow or crashed window can't stall the MIDI loop.

## End-to-end architecture

```mermaid
graph TD
    HW[(APC40 hardware)] <-->|USB MIDI| IO
    CW[Cakewalk / SONAR] <-->|loopMIDI: MCU, C4, sequencer, clock| IO

    subgraph Platform["Platform Foundation"]
        CFG[config + logging_setup]
        IO[midi_io]
    end

    subgraph Core["Application Core"]
        MAIN["__main__ run loop (20 ms)"]
        ENG[Engine]
    end

    subgraph Adapters["Protocol Adapters"]
        APC[apc40.py / lightshow.py]
        MCU[mcu.py / mcu_display.py]
        C4[c4.py]
    end

    SEQ[Sequencer<br/>midi_file / clipboard]

    subgraph UI["Companion UI Windows"]
        HUD[HUD window]
        ED[Sequencer editor]
    end

    CFG --> MAIN
    IO <--> MAIN
    MAIN --> ENG
    ENG <--> APC
    ENG <--> MCU
    ENG <--> C4
    ENG <--> SEQ
    ENG -->|UDP JSON snapshots| HUD
    ENG <-->|UDP JSON state / commands| ED
```

At runtime the entry point loads config, sets up logging and opens the MIDI ports by name. Every 20 ms it drains the APC40, MCU and C4 input into the `Engine`, calls `tick()`, and updates the HUD and editor. The sequencer is the exception. It reacts to MIDI Clock directly on the MIDI input thread, so its timing doesn't depend on the loop.

```mermaid
sequenceDiagram
    participant HW as APC40
    participant E as Engine
    participant P as MCU / C4 adapters
    participant CW as Cakewalk
    participant UI as HUD / Editor
    HW->>E: button / fader / knob
    E->>P: encode MCU / C4 message
    P->>CW: MIDI over loopMIDI
    CW-->>E: LED, ring, meter, LCD feedback
    E->>HW: de-duplicated LED and ring writes
    E-->>UI: UDP state snapshot
```

## Core modules

| Module | What it covers | Docs |
|---|---|---|
| Application Core and Orchestration | CLI, startup, the run loop, `Engine`, and `pyproject.toml` | [Application_Core_and_Orchestration](Application_Core_and_Orchestration.md) |
| Platform Foundation (Config, Logging, MIDI I/O) | Layered immutable config, rotating log, port-name resolution on top of `python-rtmidi` | [Platform_Foundation_(Config,_Logging,_MIDI_I_O)](<Platform_Foundation_(Config,_Logging,_MIDI_I_O).md>) |
| Control Surface and DAW Protocol Adapters | Pure encode/decode code for the APC40, MCU and C4 protocols | [Control_Surface_and_DAW_Protocol_Adapters](Control_Surface_and_DAW_Protocol_Adapters.md) |
| Sequencer | Clock-driven step sequencer, drum maps, MIDI file import/export, clipboard reader | [sequencer](sequencer.md) |
| Companion UI Windows | The HUD and sequencer editor, with their UDP link and lifecycle | [Companion_UI_Windows](Companion_UI_Windows.md) |

Sub-module docs:

- [app_entrypoint](Application_Core_and_Orchestration/app_entrypoint.md)
- [configuration_and_logging](<Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md>)
- [midi_io](<Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md>)
- [apc40_device](Control_Surface_and_DAW_Protocol_Adapters/apc40_device.md)
- [mackie_control_protocol](Control_Surface_and_DAW_Protocol_Adapters/mackie_control_protocol.md)
- [c4_surface](Control_Surface_and_DAW_Protocol_Adapters/c4_surface.md)
- [hud](Companion_UI_Windows/hud.md)
- [sequencer_editor](Companion_UI_Windows/sequencer_editor.md)

## Build and run

The only build artifact is `pyproject.toml`. The repo has no CI, container or deployment files.

- **Build and packaging:** the `uv_build` backend, Python 3.14 or newer. Runtime dependencies are `python-rtmidi` and `pyyaml`.
- **Run:** installing the package creates the `apc40sonar` console script (`apc40sonar:main`).
- **Test:** `pytest`, as a dev dependency. `pythonpath = ["src"]` and `testpaths = ["tests"]` are configured.
- **Configuration:** port names and tuning options come from defaults, an optional `.env` file and environment variables, in that order. See [configuration_and_logging](<Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md>).

Details on packaging, the entry point and the test setup are in [Application_Core_and_Orchestration](Application_Core_and_Orchestration.md).