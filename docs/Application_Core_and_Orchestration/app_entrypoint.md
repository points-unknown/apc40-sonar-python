# app_entrypoint

## Purpose

`app_entrypoint` is the runtime heart of **apc40sonar**, a control-surface engine that connects an Akai APC40 (original) to Cakewalk by BandLab. It has two files:

- `src/apc40sonar/__main__.py` is the command-line entry point. It parses arguments, opens MIDI ports, builds the `Engine`, and runs the 20 ms polling loop. It also manages the child processes for the HUD and the sequencer editor.
- `src/apc40sonar/engine.py` holds the `Engine` class. It has no ports of its own. It translates APC40 messages into Mackie Control (MCU) messages, renders MCU feedback back onto the APC40, and tracks the state shown on the HUD.

The `apc40sonar` console script is declared in `pyproject.toml`. See [build_config](build_config.md) for that.

## Architecture

```mermaid
graph TD
    CLI["__main__.main / _run"] --> Parser[build_parser]
    CLI --> Ports["MIDI ports<br/>APC40, MCU, C4, SEQ, CLOCK"]
    CLI --> Eng[Engine]
    CLI --> Hud[_Hud]
    CLI --> Ed[_SeqEditor]
    Ports -->|"_drain"| Eng
    Eng -->|apc_out| APC[apc40.Apc40Output]
    Eng -->|mcu_send| MCU[loopMIDI APC40-IN]
    Eng -->|c4_send| C4[C4 cable]
    Eng --> Seq[sequencer.Sequencer]
    Hud -->|UDP snapshots| HudProc[hud child process]
    Ed -->|UDP state / commands| EdProc[seq_editor child process]
```

### Run loop

Each iteration of `_run` does the following, then sleeps for `POLL_SECONDS` (0.02 s):

```mermaid
sequenceDiagram
    participant L as _run loop
    participant E as Engine
    L->>E: _drain(apc_in) -> on_apc_message
    L->>E: _drain(mcu_in) -> on_mcu_message
    L->>E: _drain(c4_in) -> on_c4_message
    L->>E: tick()
    L->>E: hud.update(eng) -> hud_snapshot()
    L->>E: editor.update(eng) -> seq_state(), seq_command()
```

Per-message handler exceptions are logged and skipped in `_drain`. HUD and editor failures disable only that helper, so MIDI keeps running.

## `__main__.py`

| Component | Responsibility |
|---|---|
| `build_parser`, `main` | Flags: `--list-ports`, `--lightshow`, `--no-show`, `--monitor`, `--hud/--no-hud`, `--reset-hud-position`, `--env`. `--list-ports` prints the ports and the config check, then exits. |
| `_report_config` | Prints each configured port and whether it resolves. The APC40 and MCU ports are required for the check to pass. The sequencer, clock and C4 ports are optional. |
| `_run` | Orchestrates startup:<br>1. Resolve the APC40 mode and open the APC40 ports.<br>2. Send the APC40 introduction (type 0).<br>3. Build the `Engine` with frame counts converted from milliseconds.<br>4. Play the lightshow and render the baseline.<br>5. Start the HUD and connect the C4.<br>6. Run the loop.<br>On Ctrl+C it plays the goodbye animation. In `finally` it stops the helpers and sends all-notes-off. |
| `_open_mcu`, `_open_c4`, `_open_sequencer` | Open the optional cables best-effort and degrade gracefully when one is missing. `_open_sequencer` builds the `Sequencer`, loads the saved pattern, and attaches the clock callback on rtmidi's thread. |
| `_drain` | Dispatches queued messages from a port, isolating handler failures. |
| `_SeqEditor` | Spawns the editor window as a child process only while Scene 2 (sequencer mode) is active. It publishes state over UDP and applies editor commands (including MIDI export and import). It autosaves the pattern to `current.json` and stores `display_lead_ms` in `settings.json`. |
| `_Hud` | Runs the HUD child process and a throttled snapshot publisher. It checks the child about once a second. |
| `_pattern_file`, `_settings_file`, `_load_settings` | Paths and persistence under `cfg.seq_dir`. Saved settings override `.env`. |

## `engine.py` – `Engine`

The caller feeds `Engine` raw messages, and it never owns ports. It sends output through the `apc_out`, `mcu_send` and optional `c4_send` callables. Time is counted in frames (one `tick()` per frame).

Main responsibilities:

- **APC40 to MCU (`on_apc_message`, `on_apc_cc`, `on_apc_note`).**
  - Faders become pitch bend.
  - Track Control knobs become relative V-pot deltas. Noise and wrap are gated by `_knob_delta`.
  - Transport, bank and cursor buttons, Undo/Redo, and one-shot or locked Shift are handled.
  - Cue Level and Nudge become jog steps, rate-limited by `JOG_BUDGET_PER_FRAME`.
  - The crossfader zooms.
  - Track Selection in Generic Mode is detected from a Device-knob dump.
- **MCU to APC40 (`on_mcu_message`, `on_mcu_note`, `on_mcu_cc`, `on_mcu_meter`, `on_mcu_sysex`).**
  - LED notes render as button LEDs.
  - Ring values render on the knob rings.
  - Meters render on the clip grid with software decay.
  - LCD SysEx and the 7-segment display feed the HUD state.
- **Modes.** The Scene buttons select Tracking, Sequencer (Scene 2) or Mixing (`set_mode`). The utility row changes with the mode. Knob modes are pan and send A/B/C (`set_knob_mode`).
- **C4 plug-in control.** `c4_connect` starts the handshake. `_c4_tick` and `_c4_setup_step` bring the C4 to channel-strip mode, and the Device knobs then drive an 8-parameter window onto the selected plug-in. It also handles paging, the on/off switch (`_c4_toggle_switch`) and ring rendering.
- **Step sequencer UI.** The grid shows 5 lanes by 8 steps per page. Pads tap-cycle, hold-plus-knob sets velocity, and a long press turns a step off. `seq_command` applies editor edits and `seq_state` exports state.
- **HUD (`toast`, `hud_snapshot`).** `hud_snapshot` returns an immutable `HudSnapshot`.
- **`tick` and `render_baseline`.** `tick` advances flashes, meter decay, zoom idle, long-press detection and other timers. `render_baseline` draws the resting surface.

## Dependencies on other modules

- Config, logging and MIDI I/O (`config.Config`, `logging_setup`, `midi_io`): see [Platform Foundation](../Platform_Foundation_(Config,_Logging,_MIDI_I_O).md).
- `apc40`, `lightshow`, `mcu`, `mcu_display` and `c4`: see [Control Surface and DAW Protocol Adapters](../Control_Surface_and_DAW_Protocol_Adapters.md).
- `sequencer`, `midi_file` and `clipboard`: see [sequencer](../sequencer.md).
- `hud_link`, `hud_state`, `seq_link`, and the `hud` and `seq_editor` child processes: see [Companion UI Windows](../Companion_UI_Windows.md).
- Packaging and the `apc40sonar` entry point: see [build_config](build_config.md).
- Parent module: [Application Core and Orchestration](../Application_Core_and_Orchestration.md).
