# Companion_UI_Windows

## Purpose

`Companion_UI_Windows` holds the two small tkinter windows that sit beside the APC40/Cakewalk (Sonar) session. Each runs as its own process and talks to the main app over loopback UDP carrying JSON. A slow or crashed window therefore can't stall the MIDI loop.

| Window | Role | Direction |
|---|---|---|
| **HUD** (`hud.py`) | Always-on-top, borderless status display: knob mode, bank, selection, transport, timecode, strip names/values/meters, and Device-knob plug-in parameters. | Read-only. The app sends snapshots and the HUD sends nothing back. |
| **Sequencer editor** (`seq_editor.py`) | Grid editor for the step-sequencer pattern: cells, lanes, drum maps, import/export, and the APC40 view rectangle. | Two-way. It shows the app's state and sends edit commands back. |

## Architecture

Both windows use the same split-process pattern. The app publishes complete state snapshots. Each window polls its socket about every 30 ms and renders only what changed. Because every datagram is a full snapshot, lost packets are harmless. A 1 s heartbeat covers late-starting windows.

```mermaid
flowchart LR
    subgraph App["Main app process"]
        ENG[Engine / Sequencer state]
        HP[HudPublisher + HudProcess]
        SP[StatePublisher + Receiver]
        ENG --> HP
        ENG --> SP
        SP -- applies commands --> ENG
    end
    subgraph HUDP["HUD process"]
        HUD[HudApp<br/>hud_state, hud_view, Tk]
    end
    subgraph EDP["Editor process"]
        ED[EditorApp<br/>Tk]
    end
    HP -- "UDP JSON snapshot" --> HUD
    SP -- "UDP JSON state (port)" --> ED
    ED -- "UDP JSON cmd (port+1)" --> SP
```

Both windows share a few mechanisms:

```mermaid
flowchart TD
    Poll["Tk after(): poll every 30 ms"] --> Newest["Keep newest valid payload"]
    Newest --> Render["Render changed widgets only"]
    Parent["_check_parent every 2 s"] --> Exit["Exit if --parent-pid is gone"]
    Newest -. "no data for 2.5 s" .-> Stale["Show no-link / not-responding status"]
```

- **Lifecycle.** The app launches each window with `--parent-pid`, and the window closes itself when that process disappears. The HUD is respawned with exponential backoff after a crash. A user Quit (exit code 0) is not respawned.
- **Layering.** In the HUD, pure data (`hud_state`) and view-model code (`hud_view`) are kept separate from the socket code (`hud_link`) and the Tk window (`hud.py`). In the editor, pure helpers are kept separate from `seq_link.py` and `EditorApp`. That keeps most logic testable without a display.
- **State ownership.** The editor never edits the pattern locally. Every edit goes to the app and comes back as new state, so the window and the APC40 LEDs always agree.
- **Windows focus.** Ctypes helpers keep Cakewalk focused (no-activate window style, DPI awareness), with fallbacks off Windows.

## Core components

| Component | Source | Documentation |
|---|---|---|
| HUD: `HudApp`, `HudSnapshot`, `hud_view`, `hud_link` | `hud.py` and related files | [hud](Companion_UI_Windows/hud.md) |
| Sequencer editor: `EditorApp`, `seq_link` | `seq_editor.py`, `seq_link.py` | [sequencer_editor](Companion_UI_Windows/sequencer_editor.md) |

The sequencer editor reuses the HUD's `_pid_alive` and `_set_dpi_aware` helpers.