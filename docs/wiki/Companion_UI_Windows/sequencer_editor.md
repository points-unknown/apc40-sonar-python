# sequencer_editor

The `sequencer_editor` module is the Tkinter window for viewing and editing the step-sequencer pattern. It is made of two source files:

- `src/apc40sonar/seq_editor.py` holds the window (`EditorApp`), the pure helpers and the CLI entry point.
- `src/apc40sonar/seq_link.py` holds the localhost UDP/JSON link between the main app and the window.

The editor runs as its own process, like the [HUD](hud.md). A slow or crashed window can therefore never stall MIDI. The pattern itself lives in the app (see [sequencer](../sequencer.md)). The window is a view plus a remote control, so it always agrees with the APC40 grid.

The app launches the editor when it enters the Step Sequencer (Scene 2) and closes it on leaving. See [app_entrypoint](../Application_Core_and_Orchestration/app_entrypoint.md) for the `_SeqEditor` wrapper. You can also start it by hand:

```
uv run python -m apc40sonar.seq_editor [--env PATH] [--port N] [--dir PATH] [--parent-pid PID]
```

## Architecture

```mermaid
graph LR
    subgraph App process
        SEQ[Sequencer<br/>pattern state] --> PUB[StatePublisher]
        PUB --> S1[Sender]
        R2[Receiver<br/>port+1] --> SEQ
    end
    subgraph Editor process
        R1[Receiver<br/>port] --> ED[EditorApp<br/>Tk window]
        ED --> S2[Sender<br/>port+1]
    end
    S1 -- "UDP JSON state" --> R1
    S2 -- "UDP JSON cmd" --> R2
    ED --> FS[(pattern dir:<br/>drum-maps/, clipboard.mid,<br/>editor-window.txt)]
    ED --> CB[clipboard.get_midi]
```

The two channels are one-way, and each is a small datagram on `127.0.0.1`:

| Direction | Port | Payload |
|---|---|---|
| app → editor | `SEQ_EDITOR_PORT` | `{"v":1,"state":{...}}`: the whole pattern, playhead, APC40 page and status |
| editor → app | `SEQ_EDITOR_PORT + 1` | `{"v":1,"cmd":{"op":...}}`: an edit command |

The port and pattern folder come from `Config.seq_editor_port` and `Config.seq_dir`. See [configuration_and_logging](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md). The `--port` and `--dir` flags override them.

## seq_link.py

- **`encode(kind, body)` / `decode(data, kind)`**
  - `encode` produces compact JSON with a protocol version (`v = 1`).
  - `decode` returns the body, or `None` for malformed JSON, a wrong version or a missing kind. Garbage is silently dropped.
- **`Sender`**
  - A non-blocking, fire-and-forget UDP sender.
  - `OSError` is swallowed, because a closed editor is normal.
- **`Receiver`**
  - A bound, non-blocking UDP socket.
  - `poll(kind)` drains every waiting datagram and returns the valid bodies, oldest first.
  - On Windows it disables `SIO_UDP_CONNRESET`, so an ICMP "port unreachable" doesn't raise errors.
- **`StatePublisher`** (app side)
  - `publish(state)` is rate-capped at `min_interval` (0.03 s).
  - It skips unchanged states until the `heartbeat` (1 s) elapses.
  - `reset()` forces the next send, which is used when a new editor window opens.
  - A lost packet is harmless, because every state is complete.

## seq_editor.py

### Pure helpers (testable without a display)

| Function | Purpose |
|---|---|
| `nearest_level(velocity, velocities)` | Maps a velocity to the closest level name (`normal`, `accent`, `soft`), or `None` for 0. |
| `cell_color` / `_blend` | Level color blended toward the off color. Quieter velocities are dimmer. Off cells mark every fourth step. |
| `wheel_velocity(current, up, fine, velocities)` | Wheel step of ±5 (±1 with Shift), clamped to 1..127. An off step starts at the `normal` level. |
| `maps_dir`, `map_file_name`, `saved_maps` | Drum-map files in `<pattern_dir>/drum-maps/*.json`. File names are sanitised, and maps are listed by stem. |
| `_window_file` | `<pattern_dir>/editor-window.txt`, which stores the window position. |
| `_pid_alive` | Delegates to `hud._pid_alive`. |

### EditorApp

```mermaid
sequenceDiagram
    participant App as apc40sonar app
    participant E as EditorApp
    participant U as User
    App->>E: state (on change / heartbeat)
    E->>E: _poll (every 30 ms) → _render
    U->>E: click / wheel / menu
    E->>App: cmd {"op": ...}
    App->>App: apply on run loop, update APC40 LEDs
    App->>E: new state
```

**The loop.**
- `_poll` runs every `POLL_MS` (30 ms). It keeps only the latest state and calls `_render`.
- If nothing arrives for `STALE_SECONDS` (2.5 s), the status shows "apc40sonar is not responding".
- `_check_parent` runs every 2 s and closes the window when `--parent-pid` is gone.

**Rendering.**
- `_render_lanes` builds or updates the lane column. It leaves a field alone while it has focus, so typing isn't overwritten.
- `_render_grid` redraws cells only when the `_grid_key` changes (steps, velocities, levels).
- `_render_overlays` draws the blue APC40 8×5 view rectangle and the white playhead every frame.
- The playhead lead is `lead_ms`, which defaults to 40.
- Sizes are scaled by the screen DPI.

**Mouse and APC40 view.**

| Gesture | Command |
|---|---|
| Click a cell | `cycle` (same as a pad tap) |
| Right-click a cell | `velocity` set to 0 |
| Wheel on a cell | `velocity` ±5 (Shift: ±1) |
| Click a step number | `view` with `step_page` |
| Click a lane number | `view` with `lane_page` |
| Right-click a lane | Menu: `move_lane`, `add_lane`, `remove_lane` |
| Edit a lane name or note | `lane` with `name` or `note` |

**Menus and toolbar.**

| Menu | Actions |
|---|---|
| File | Paste from Sonar (Ctrl+V), Import .mid (Ctrl+O), Export .mid (Ctrl+E), Open patterns folder |
| Pattern | Add lane, Clear all steps, Length, MIDI channel |
| Drum map | Built-in `sq.DRUM_MAPS`, saved maps, Save / Import / Export map |
| View | Always on top, Playhead lead |

The toolbar has a Steps spinbox plus Export and Paste buttons.

The commands sent are `steps`, `channel`, `map`, `lead`, `import`, `export`, `clear` and the lane/view/velocity/cycle commands above.

**Import, export and clipboard.**
- Paste reads MIDI via `clipboard.get_midi()`. It writes `clipboard.mid` into the pattern directory and sends `import` with the path.
- Import and export themselves are performed by the app. See [sequencer](../sequencer.md) for `midi_file` and `clipboard`.
- The editor only asks for confirmation and sends the command.

**Drum maps.**
- Built-in maps cannot be overwritten.
- `sq.map_to_dict` and `sq.map_from_dict` serialise lanes to JSON.
- Applying a map sends the whole `map` command.

**Window position.**
- `_on_configure` debounces for 500 ms, then `_save_geometry` writes `+x+y` to `editor-window.txt`.
- `_restore_geometry` reads it back on the next open.

### main()

1. Parse the arguments and `load_config`.
2. Bind `Receiver(port)`. If that fails, print an error and return 1.
3. Create `Sender(port + 1)` and call `hud._set_dpi_aware()`.
4. Run `EditorApp.run()` (the Tk mainloop), then close both sockets.

## Design notes

- **Process isolation.** UDP with a non-blocking sender on the app side means a missing editor costs nothing.
- **App owns the state.** The window never mutates the pattern locally, so all edits round-trip through the app. This keeps the APC40 LEDs and the window consistent.
- **Resilience.** Full-state snapshots plus a heartbeat make the link tolerant of loss and of late-starting windows.
- **Windows-oriented.** The UI uses Segoe UI and Consolas fonts. `os.startfile` is used only on `win32`.
