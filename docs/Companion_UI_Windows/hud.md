# HUD Module

The HUD is a small, always-on-top, borderless tkinter window that shows the live state of apc40sonar (knob mode, bank, selected track, transport, timecode, per-strip names, values, meters and Device-knob plug-in parameters). It runs as a **separate process** fed by UDP JSON snapshots on loopback, so a crash, hang or window drag can never stall the MIDI loop.

Files: `src/apc40sonar/hud.py` (window and CLI), `hud_link.py` (transport and child process), `hud_state.py` (snapshot data), `hud_view.py` (pure view model).

Related modules: [Companion_UI_Windows](../Companion_UI_Windows.md), sibling [sequencer_editor](sequencer_editor.md) (same split-process pattern), [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md) (the `Engine` builds snapshots, and `_Hud` in `__main__.py` launches and feeds the HUD), and [configuration_and_logging](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md) (`HUD_*` settings).

## Architecture

```mermaid
flowchart LR
    subgraph Main["Main app process"]
        E[Engine.hud_snapshot] --> P[HudPublisher]
        HP[HudProcess<br/>spawn / respawn]
    end
    P -- "UDP JSON 127.0.0.1" --> R
    HP -. "subprocess: python -m apc40sonar.hud" .-> App
    subgraph HUD["HUD process"]
        R[HudReceiver] --> App[HudApp poll loop]
        App --> S[hud_state.from_dict]
        S --> V[hud_view.build_view]
        V --> W[Tk widgets]
    end
```

Layering keeps I/O at the edges:

| Layer | File | Responsibility |
|---|---|---|
| Data | `hud_state.py` | `HudSnapshot`: frozen dataclass, pure data; `to_dict` / `from_dict` |
| View model | `hud_view.py` | Pure functions: snapshot to strings/colors (`HudView`, `StripView`), layout math, `ToastTracker` |
| Transport | `hud_link.py` | `encode`/`decode`, `HudPublisher`, `HudReceiver`, `HudProcess` |
| Window | `hud.py` | `HudApp` (Tk), Windows ctypes helpers, CLI `main` |

## Components

### hud_state: `HudSnapshot`
Immutable picture of engine state: knob mode, shift state, mode (tracking/sequencer/mixing), transport, loop/zoom/meters flags, per-strip rec/solo/mute, selection, bank offset (`bank_exact` false when estimated from Bank/Channel presses), LCD text, strip names/values/peeks, timecode, assignment, meter levels/clips, C4 plug-in state (`c4_state` off/waiting/ready, slot, plugin, 8 labels/values, switch) and `toasts` as `(id, text)` pairs. Equal snapshots need no resend (frozen dataclass equality). `from_dict` ignores unknown keys, keeps defaults for missing ones, and converts JSON lists back to tuples, so engine and HUD versions may differ slightly. `STRIPS = 8`.

### hud_link: transport
- Wire format: one UTF-8 JSON object per datagram, `{"v": 1, "seq": n, "info": {...}, "state": {...}}`. `decode` returns `None` for malformed data, a wrong `v`, or a non-dict `state`.
- **`HudPublisher`** (engine side): non-blocking UDP `sendto`; `due()` lets callers skip building a snapshot; `publish()` sends only when the snapshot changed and `min_interval` (50 ms) has passed, or when the 1 s heartbeat is due. Socket errors are swallowed (logged once; `ConnectionResetError` is ignored because nobody listening is normal).
- **`HudReceiver`** (HUD side): non-blocking bound socket; `poll()` drains everything and returns only the newest valid payload. On Windows it disables `SIO_UDP_CONNRESET`.
- **`HudProcess`**: starts the HUD as a child (`CREATE_NO_WINDOW` on Windows). `poll()` respawns on a non-zero exit with exponential backoff (`backoff * 2**restarts`), up to `max_restarts` (3). Exit code 0 means the user chose Quit, so it is not respawned. `stop()` terminates, then kills.

### hud_view: view model
- `build_view(snapshot, info, linked, toast)` produces a `HudView`. With no link, state is greyed out and the toast is cleared.
- `status_label` priority: no link, strip-layout warning, missing Cakewalk MCU in/out port (from `info["mcu_in"]` / `info["mcu_out"]`), Cakewalk idle, otherwise empty.
- `mode_label`, `bank_label` (`Sequencer | Trk ~17-24`), `selection_label`, `plugin_label` (`FX 2: Name (Track 3: "Vox")`), `strip_views`, `meter_color` (green below 9, yellow 9+, red 12+; `METER_MAX = 13`), and `fit` (ellipsis truncation to fixed widths so the window never resizes with text).
- `ToastTracker`: shows the newest unseen toast for a duration. Toasts in the first snapshot are treated as history; a drop in ids means an engine restart.
- Geometry: `parse_position` (corner name or `x,y`; falls back to top-right), `place_window`, `corner_margin` (the inverse of `place_window`), `on_screen` (at least a 40x20 px grip must overlap a monitor).

### hud: `HudApp` and CLI
- Borderless (`overrideredirect`), alpha, topmost. `_set_window_exstyle` sets no-activate and tool-window styles so Cakewalk keeps focus, plus optional click-through (layered/transparent). `_set_dpi_aware`, `_monitor_work_areas`, and `_pid_alive` are best-effort ctypes helpers that are no-ops or fall back off Windows.
- **Layouts**: *compact* (mode, bank, selection, transport, time, badges, toast, status, plug-in line) and *expanded* (adds the 8 Device-knob parameter cells, only when a C4 is present, above 8 strip cells with name, value and R/S/M dots plus a meter canvas).
- **Interaction**: left-drag moves; on release the position is stored as a margin from the anchored corner and saved to `.hud-position.json` next to `.env` (only reused if `position` and `monitor` match). Right-click menu: layout, opacity (100/85/70/50 %), reset position, quit.
- **Timers**: `_poll` every 30 ms, `_refresh_topmost` every 2 s, `_check_parent` every 2 s (exits if `--parent-pid` is gone).

```mermaid
sequenceDiagram
    participant Tk as Tk after()
    participant App as HudApp._poll
    participant Rx as HudReceiver
    participant St as hud_state
    participant Vw as hud_view
    Tk->>App: every 30 ms
    App->>Rx: poll()
    Rx-->>App: newest payload or None
    App->>St: from_dict(payload["state"])
    App->>Vw: ToastTracker.update(toasts, now)
    App->>Vw: build_view(snapshot, info, linked, toast)
    Vw-->>App: HudView
    App->>App: _render (configure changed widgets only)
    App->>App: _keep_anchored (re-place on size change)
```

`_render` uses `_set`, which only reconfigures widgets whose value changed, and `_draw_strip` caches a key per canvas, so an idle HUD does almost no Tk work.

## Process lifecycle

```mermaid
stateDiagram-v2
    [*] --> Running: HudProcess.start
    Running --> Exited: process exits
    Exited --> Stopped: code 0 (user quit)
    Exited --> Backoff: non-zero and restarts < max
    Exited --> Stopped: restarts >= max
    Backoff --> Running: retry_at reached
    Running --> Stopped: stop()
```

## Configuration

`main` resolves each option as CLI flag, else `Config` (`HUD_*` keys in `.env`): `--port` (`hud_port`), `--position`, `--monitor`, `--margin`, `--opacity` (clamped to 0.2-1.0), `--topmost`, `--click-through`, `--layout` (`compact`/`expanded`), `--toast-ms`, `--env`, `--parent-pid`. If the UDP port cannot be bound, `main` prints an error and returns 1. Run by hand to attach to a running app:

```
uv run python -m apc40sonar.hud --layout expanded --position 100,40
```

## Design notes
- Isolation: only `hud_link.py` does I/O toward the engine; the engine never blocks on the HUD, and lost packets are harmless since every datagram is a full snapshot.
- Testability: `hud_state` and `hud_view` have no sockets or Tk.
- Loopback only (`127.0.0.1`), no authentication; protocol version `v: 1` guards against mismatches.
