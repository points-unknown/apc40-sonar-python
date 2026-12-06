# c4_surface

`src/apc40sonar/c4.py` implements the **Mackie Control C4** protocol, which the app uses as Cakewalk's *second* control surface. The APC40's Device Control knobs drive the first V-pot row of a C4. Cakewalk binds that row to 8 parameters of the selected track's current plug-in. It reports their rings and names back over the same connection.

The module is pure protocol and state. It opens no ports. It builds outgoing MIDI/SysEx tuples and decodes incoming SysEx. The ports are opened elsewhere (see [midi_io](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md) and [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md)). The main Mackie Control (MCU) protocol is covered in [mackie_control_protocol](mackie_control_protocol.md). The APC40 hardware side is covered in [apc40_device](apc40_device.md).

The authority for the protocol is Cakewalk's Mackie Control source (Control Surface SDK, `Surfaces/MackieControl/MackieControlC4*.cpp`). The module docstring points to `plans/c4-surface-plan.md`, which cites the file and line for each claim.

## Architecture

```mermaid
graph LR
    APC[APC40 Device Control knobs/buttons] --> Engine[Engine]
    Engine -->|encoders| C4[c4.py]
    C4 -->|Note/CC/SysEx tuples| Port[C4 MIDI output port]
    Port --> CW[Cakewalk C4 surface]
    CW -->|SysEx: serial query, LCD writes| InPort[C4 MIDI input port]
    InPort --> Engine
    Engine -->|is_serial_query / parse_lcd| C4
    C4 --> Disp[C4Display]
    Disp -->|strip, slot, plugin, labels, values| HUD[HUD]
```

`Engine` lives in [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md). The HUD is described in [hud](../Companion_UI_Windows/hud.md). The wiring is inferred from the module's purpose. This module only defines the protocol functions and the display state.

## Protocol summary

| Aspect | Encoding |
|---|---|
| Handshake | Cakewalk ignores all C4 input until it gets a serial reply. The C4 has no "Disable handshake" option. |
| Buttons | Note On `0x90 id vel`. Velocity `0x7F` = press. Any other velocity = release. Cakewalk drops real Note Off, so releases are Note On with velocity 0. |
| V-pots | `B0 (8*row+col) v`. Bit 6 means counter-clockwise. The low nibble is the speed, 1–15. A value of 0 would reverse the direction. |
| Rings | `B0 (0x20+8*row+col) byte`. The byte is the MCU ring byte. 0 means no parameter is bound. |
| LCDs | `F0 00 00 66 17 (0x30+row) offset chars F7`. Each row has 2 lines of 56 characters, sent as changed spans. |

## Components

### Constants
- `DEVICE_TYPE = 0x17`, `SYSEX_HEADER`, `CMD_WAKE_UP`, `CMD_SERIAL_QUERY` (0x1A) and `CMD_SERIAL_REPLY` (0x1B).
- `SERIAL` is `"APC40C4"`. Any 7 bytes work.
- Geometry: `ROWS=4`, `COLS=8`, `VPOTS=32`, `LCD_WIDTH=56`, `LCD_SIZE=112`, `CELL_WIDTH=7`.
- Button ids: `TRACK`, `CHANNEL_STRIP`, `FUNCTION`, `BANK_LEFT/RIGHT` (parameter page ∓8), `PARAM_LEFT/RIGHT` (parameter ∓1), `SHIFT` (shared with the main surface M1), `SLOT_UP/DOWN` (plug-in ±1) and `VPOT_PUSH1` (0x20 + 8*row + col).
- `PUSH_ASSIGN_PLUGIN` is V-pot push row 2 / column 4 (held with Track). It selects the upper split assignment "Plugin".
- `SWITCH_WHITELIST` is the only set of notes the app ever sends. Other C4 buttons change state shared with the main surface (Lock, Track Left/Right, M2–M4) or move the focus. Split (0x00) is never used because Cakewalk drops note 0, so the C4 stays unsplit.

### Encoders
| Function | Purpose |
|---|---|
| `button_press(b)` / `button_release(b)` | Note On with velocity `0x7F` / `0x00`. |
| `click(b)` | Press followed by release. |
| `vpot_delta(row, col, delta)` | V-pot turn. Returns `None` for 0. The speed is clamped to `VPOT_SPEED_MAX` (15). Bit 6 is set when `delta < 0`, so the value is never 0 or 0x40. |
| `serial_reply(serial)` | The answer to the serial query. It enables the surface. Bytes are masked to 7 bits and limited to 7 bytes. |
| `wake_up()` | Makes Cakewalk forget the serial, query again and refresh everything. |
| `assign_plugin_macro()` | Hold Track, push V-pot 2/4, release Track. |
| `with_shift(buttons)` | Clicks the buttons while M1 is held. Slot Down gives the first plug-in and Bank Left the first page. |

Note that `vpot_delta` here differs from the MCU version in [mackie_control_protocol](mackie_control_protocol.md): it addresses a row/column grid.

### Decoders
- `is_serial_query(raw)` checks the header and that byte 5 is `CMD_SERIAL_QUERY`.
- `parse_lcd(raw)` returns `(row, offset, text)` for an LCD write, or `None`. It rejects frames that are too short, have a bad header or terminator, have an LCD id outside 0x30–0x33, or have an offset ≥ 112. Non-printable bytes become spaces. The text is truncated to fit the 112-character row.
- `parse_banner(text)` matches `BANNER_RE` against Cakewalk's temporary first-row text, for example `Track 3: "Vox", Plugin 2: "Sonitus Delay"`. It returns `('Track 3: "Vox"', slot, plugin_or_None)`. `--None--` maps to `None`. Names may be cut off at character 56.

### `C4Display`
It holds a diff-patched copy of the four row LCDs (4 × 112 characters).

State fields:
- `seen`: True after any write.
- `version`: increments on every patch.
- `strip`, `slot`, `plugin`: from the last banner.

Methods:
- `apply(offset, text, row=0)` patches a row. It returns the banner text only when a *new* banner appears on row 0, otherwise `None`.
- `line(n, row)` returns one 56-character line.
- `cells(line, row)` splits a line into 8 cells of 7 characters.
- `labels(row)` returns the names from line 0. They are blank while the banner covers row 0.
- `values(row)` returns the values from line 1.
- `label(vpot)` and `value(vpot)` address V-pots 0–31.
- `showing_banner()` reports whether a banner is currently shown.

```mermaid
sequenceDiagram
    participant CW as Cakewalk
    participant App as Engine
    participant C4 as c4.py
    CW->>App: SysEx 1A (serial query)
    App->>C4: is_serial_query()
    App->>CW: serial_reply()
    CW->>App: LCD SysEx (banner on row 0)
    App->>C4: parse_lcd() -> C4Display.apply()
    C4-->>App: banner text (strip, slot, plugin)
    App->>CW: vpot_delta() on knob turn
    App->>CW: click(SLOT_UP) / with_shift([...])
```

## Behavior notes
- **Banner lifetime:** the banner is written over row 1's names for about a second after a plug-in or track change. `labels()` hides it, and `strip`, `slot` and `plugin` persist after it disappears.
- **Parameter mapping:** with no split, all 32 V-pots bind to parameters `offset+0 … offset+31`. Row 1 holds parameters 1–8, and so on.
- **Plug-in selection:** Cakewalk provides no direct plug-in select. The app steps with Slot Up/Down and uses M1 (`with_shift`) to jump to the first or last.
