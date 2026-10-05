# apc40_device

The `apc40_device` module is the Akai APC40 (original) hardware adapter. It has two files:

- `src/apc40sonar/apc40.py` is pure protocol. It holds note and CC numbers, builds raw MIDI and SysEx bytes, and provides `Apc40Output`, a de-duplicating LED and ring renderer.
- `src/apc40sonar/lightshow.py` plays the startup and exit animations. It uses `Apc40Output` to light every host-addressable control.

Neither file touches MIDI ports. `Apc40Output` takes a `send` callable, so the encoding can be tested without hardware. Port handling lives in [midi_io](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md). The DAW-facing protocols are covered in [mackie_control_protocol](mackie_control_protocol.md) and [c4_surface](c4_surface.md). The parent page is [Control_Surface_and_DAW_Protocol_Adapters](../Control_Surface_and_DAW_Protocol_Adapters.md).

## Architecture

```mermaid
graph TD
    Engine["Engine (engine.py)"] -->|render state| Out[Apc40Output]
    Main["__main__ startup/exit"] -->|play / goodbye| LS[lightshow]
    LS -->|frame functions| Out
    Out -->|raw 3-byte MIDI| Send["send callable (MidiPorts output)"]
    Intro[build_introduction] -->|SysEx| Send
    Builders["note_on / note_off / control_change"] --> Out
    Rings["track_ring_cc / device_ring_cc ..."] --> Engine
    Send --> HW[(APC40 hardware)]
```

`Engine` and `__main__` are documented in [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md).

## apc40.py

### Channel and address conventions

| Item | Convention |
|---|---|
| Channels 0-7 | Tracks 1-8 for strip LEDs and the clip grid. |
| Channel 0 | Global controls: Master, Scenes, transport, Pan/Send, navigation. |
| Device Control banks | Nine banks: Tracks 1-8 plus Master (`DEVICE_BANKS = 9`). Device buttons and knobs report on the selected bank's channel (0-8). |
| Per-track notes | 48 Record Arm, 49 Solo, 50 Activator (mute), 51 Track Select, 52 Clip Stop, 53-57 clip rows 1-5. |
| Global notes | 58-65 utility row, 80 Master, 82-86 Scenes, 87-90 Pan/Sends, 91-93 transport, 94-97 navigation, 98-101 Shift/Tap/Nudge. |
| Note 81 | Stop All Clips. It is input only and has no LED the host can address. |
| CCs | 7 track level, 14 master, 15 crossfader, 47 cue level (relative). Rings use 16-23 (device position), 24-31 (device style), 48-55 (track position) and 56-63 (track style). |

Clip colour states are `CLIP_OFF` 0, green 1/2 (solid/blink), red 3/4 and yellow 5/6. Ring styles are `RING_OFF` 0, `RING_SINGLE` 1, `RING_VOLUME` 2 and `RING_PAN` 3.

### Message builders

`note_on`, `note_off` and `control_change` return plain int tuples. Each masks the channel to 4 bits and the data bytes to 7 bits. `note_off` produces a real `0x80` message, not a Note On with velocity 0.

`track_ring_cc`, `track_ring_style_cc`, `device_ring_cc` and `device_ring_style_cc` convert a 1-based knob index (1-8) into the matching CC number.

### Operating mode and introduction

`resolve_mode` accepts a name (`generic`, `ableton`, `alt-ableton` and its aliases), an int, or a numeric string such as `"0x41"` or `"65"`. It returns the mode byte (0x40, 0x41 or 0x42). It raises `ValueError` for anything else.

`build_introduction` builds the Type 0 SysEx message:

```
F0 47 <DeviceID> 73 60 00 04 <Mode> <Major> <Minor> <Bugfix> F7
```

The host should send it before any other APC40-specific message. The defaults are Generic mode (0x40), version 0.1.0 and the broadcast device ID 0x7F.

### Apc40Output

`Apc40Output` keeps a cache keyed by `(kind, channel, number)` that holds the last value sent. `_emit` skips a write when the new value matches the cached one, unless `force=True`. This keeps feedback traffic low. Use `force=True` for controls that the device also drives locally, such as mode buttons and MCU-authoritative strip LEDs. For those, the cache can go stale and block a write that is needed.

```mermaid
flowchart LR
    A[semantic helper] --> B["note() / cc()"]
    B --> C{force or value changed?}
    C -- no --> D[suppress]
    C -- yes --> E["send(message); update cache"]
```

| Method | Behaviour |
|---|---|
| `note` | Velocity 0 sends Note Off. Any other value sends Note On. |
| `cc` | Sends a control change on the given channel. |
| `strip_led` | Record Arm, Solo, Activator or Select LED for a track (0-7). |
| `clip_pad` | Clip pad for track 0-7 and row 1-5, with colour state 0-6. |
| `clip_stop` | Clip Stop LED for a track. |
| `global_note` | Global LED. Utility-row notes are written to all nine bank channels so they stay visible in every bank. All other global notes go to channel 0. |
| `ring_position`, `ring_style` | Ring CC writes. The channel selects the Device Control bank (0-8). Track rings use channel 0. |
| `clear_all` | Forces every host-addressable LED and ring off. Note 81 is omitted. |

## lightshow.py

The lightshow is a sequence of frames. Each frame is a function that takes an `Apc40Output`. `FRAME_MS = 50` sets the delay between frames. Frames always write with `force=True`, because the show must not be suppressed by the cache.

```mermaid
sequenceDiagram
    participant Caller
    participant play
    participant Out as Apc40Output
    Caller->>play: play(out, on_frame=...)
    loop each frame from frames()
        play->>Out: frame(out)
        play-->>Caller: on_frame(index)
        play->>play: sleep(frame_ms)
    end
    play->>Out: clear_all()
```

`frames()` yields, in order:

1. `clear_all`.
2. Six `_color_chase` steps. The grid and Clip Stops cycle through the six colour states, offset per track. Strip LEDs and globals stay lit through `_light_globals`.
3. Five `_ring_sweep` steps. Both ring banks use volume style and sweep position, with a per-knob offset on the device bank.
4. `light_everything`. It lights the clip grid, the strip LEDs and all global LEDs. It also sets the device rings to volume style and the track rings to single style, both at position 64.
5. `clear_all`.

`goodbye_frames()` yields the exit animation. The grid fills red, then drains row by row, then `clear_all` runs. `goodbye()` plays it and leaves the panel dark.

`play` and `goodbye` take an injectable `sleep` callable so tests can run without delay. `play` also takes an optional `on_frame(index)` callback.

After `play`, the caller renders the resting state with `Engine.render_baseline()`. That state is Pan mode, centred rings, and Master and Scene 5 lit. See [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md).

## Design notes

- The protocol authority is `docs/apc40-output-reference.md` and `docs/apc40-communications-protocol.md` (Akai rev 1). I did not read those files, so the details above come from the module docstrings and code.
- Keeping `apc40.py` free of I/O makes it easy to unit-test against a list-collecting `send`.
- Generic mode is the default because it matches the validated prototype. Ableton modes are selectable through `resolve_mode`.
