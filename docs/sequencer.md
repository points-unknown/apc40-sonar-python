# sequencer

The `sequencer` module is a clock-driven step sequencer for the APC40 + Cakewalk/Sonar setup. It holds a pattern (lanes × steps × velocity), plays it in sync with MIDI Clock sent by Cakewalk, and converts patterns to and from Standard MIDI Files and the Windows clipboard.

It consists of three files:

| File | Role |
|---|---|
| `src/apc40sonar/sequencer.py` | `Sequencer`, `Lane`, drum maps, clock handling, save/load |
| `src/apc40sonar/midi_file.py` | Pattern ⇄ Standard MIDI File (export / import) |
| `src/apc40sonar/clipboard.py` | Reads Sonar's copied MIDI clip from the Windows clipboard |

## Architecture

```mermaid
graph LR
    CW[Cakewalk / Sonar] -- "MIDI Clock, Start/Stop/Continue, SPP (loopMIDI)" --> IN[MIDI input callback]
    IN --> SEQ[Sequencer.on_clock]
    SEQ -- "Note On/Off via send()" --> OUT[Sequencer output cable] --> CW
    RL[Run loop: pads, editor commands] -- edits --> SEQ
    CB[clipboard.get_midi] --> MF[midi_file.import_pattern]
    MF -- "pattern dict" --> SEQ
    SEQ -- "to_dict()" --> EX[midi_file.export]
    SEQ -- "version, display_step" --> ED[Editor window / autosave / LEDs]
```

The wiring happens in the application entry point (see [app_entrypoint](Application_Core_and_Orchestration/app_entrypoint.md)). The editor window that displays the state and sends edits is documented in [sequencer_editor](Companion_UI_Windows/sequencer_editor.md). Port opening is covered in [midi_io](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md), and `Config` values such as step length and velocities in [configuration_and_logging](Platform_Foundation_(Config,_Logging,_MIDI_I_O)/configuration_and_logging.md).

## sequencer.py

### Data model

- **`Lane`** (frozen dataclass): `note`, `channel` (1–16, default 10), `name`. `label` returns `name` or `default_name(note)`.
- **`note_label(note)`**: `C1`-style names using Cakewalk numbering (60 = C4).
- **`default_name(note)`**: General MIDI drum name, falling back to `note_label`.
- **Drum maps** (`DRUM_MAPS`): built-in lane sets: General MIDI (10), General MIDI extended (16), Addictive Drums 2 (16) and (32). The AD2 maps are not GM-compatible (e.g. 42 is a side stick).
- **`map_to_dict` / `map_from_dict`**: serialize lanes as saved drum maps (the editor writes them as JSON). `map_from_dict` clamps note/channel, caps lanes at `MAX_LANES`, and raises `ValueError` if malformed or empty.

Limits: `MAX_STEPS = 64`, `MAX_LANES = 32`. Defaults: 16 steps, 10 GM drum lanes, velocities `normal=100`, `accent=127`, `soft=60`.

### Sequencer

Constructor: `Sequencer(send, *, lanes, steps, velocities, step_clocks=6, clock=time.monotonic)`. `send` receives 3-byte MIDI messages. `gate_clocks = step_clocks // 2` (min 1). The pattern is a list of per-lane rows holding velocities (0 = off).

**Editing** (run-loop thread; all under an `RLock`, each bumping `version`):

| Method | Behaviour |
|---|---|
| `set_velocity`, `cycle` | Set a step; `cycle` goes off → normal → accent → soft → off |
| `level` | Nearest level band for a step velocity, or `None` when off |
| `clear` | Empty the pattern |
| `set_lane`, `set_channel` | Change note/name of a lane, or the channel of all lanes. An empty name follows the note |
| `add_lane`, `remove_lane`, `move_lane` | Restructure rows; the last lane must remain |
| `apply_map` | Apply drum-map lanes by row index, keeping steps. A longer map adds rows |
| `set_steps` | Change length. Shortening keeps hidden steps in memory; saving writes only the current length |

Changing a lane's note or channel, or removing it, ends any sounding note first so no note hangs.

**Save/load**: `to_dict()` yields `{"steps", "lanes": [{note, channel, name, steps}]}`. `load_dict()` validates and clamps, returning `False` and leaving the pattern unchanged if malformed.

### Clock semantics

`on_clock(message)` is called straight from the MIDI input callback thread, so notes are emitted the moment a clock arrives, independent of the 20 ms run loop.

```mermaid
stateDiagram-v2
    [*] --> Stopped
    Stopped --> Running: Start (position=0, flush offs)
    Stopped --> Running: Continue
    Running --> Stopped: Stop (flush offs)
    Running --> Running: Clock (0xF8) → _clock()
    Running --> Running: Song Position (flush, position = sixteenths × 6)
```

- After **Start**, the next clock is the downbeat (position 0).
- **Song Position Pointer** counts sixteenths (6 clocks each); the next clock plays at that position.
- Clocks are ignored while stopped.

```mermaid
flowchart TD
    A[Clock arrives] --> B[Update smoothed clock period<br/>ignore gaps ≥ 0.25 s]
    B --> C[Send Note Offs whose due clock ≤ position]
    C --> D{position % step_clocks == 0?}
    D -- no --> Z[return]
    D -- yes --> E[step = position / step_clocks mod steps]
    E --> F[For each lane with velocity > 0]
    F --> G{Note already pending?}
    G -- yes --> H[Send Note Off first - retrigger]
    G -- no --> I
    H --> I[Send Note On, schedule Off at position + gate_clocks]
```

### Playhead display

`playing_step` returns the sounding step, or `None` while stopped. `display_step(lead)` projects the playhead `lead` seconds ahead using the smoothed clock period (exponential smoothing factor 0.1; elapsed time capped to 4 periods), compensating for run loop, USB and redraw latency in the LEDs and the editor.

### Threading

Clock input and edits run on different threads; the `RLock` serialises them. Consumers poll `version` to detect changes (editor sync, autosave). `all_notes_off()` is called on exit.

## midi_file.py

Converts between `Sequencer.to_dict()` patterns and Standard MIDI Files. PPQ is 480; one step is a sixteenth (120 ticks); 16 steps per bar.

### Export

- `pattern_events(pattern, bars)` repeats the pattern to fill `bars` bars of 4/4, wrapping as playback does, with a half-step gate. At equal ticks Note Offs sort first so repeated notes are not cut short.
- `to_midi_bytes` writes **format 1, a single track** (Cakewalk would split format 0 into one track per channel). It has a track name and 4/4 time signature, but no tempo event, so notes follow the project's tempo.
- `export(seq, directory, bars, stamp)` writes `pattern-<stamp>.mid` and returns the path.

### Import

- `read_notes(data)` parses format 0/1 files and returns `(division, [(tick, channel, note, velocity)])` for note-ons. SMPTE timing, bad headers and truncated tracks raise `MidiFileError`. `_track_notes` handles running status, meta and sysex events.
- `import_pattern(data, current)` snaps notes to the nearest sixteenth counted from the first bar containing notes. Steps are rounded up to whole bars (max 64). Existing lanes keep their names and order and have their steps replaced. New notes get new lanes, lowest first, up to `MAX_LANES`. Simultaneous hits keep the highest velocity. `_repeat_length` collapses a clip made of identical repeated bars into one cycle. It returns `(pattern_dict, summary)`, where the summary reports note count, steps, repeat length, new lanes and anything dropped.

```mermaid
flowchart LR
    D[SMF bytes] --> R[read_notes] --> S[snap to sixteenths] --> L[map notes to lanes] --> P[_repeat_length] --> O[pattern dict + summary]
    O --> LD[Sequencer.load_dict]
```

## clipboard.py

Reads the MIDI clip Sonar copies to the Windows clipboard. Sonar places a private `CF_CAKEWALK_SONAR` format, a registered `Standard MIDI File` format, and `CF_RIFF` (RMID-wrapped SMF).

- `get_midi()` tries the SMF format, then `CF_RIFF`. It returns bytes starting with `MThd`, or `None`.
- `unwrap_rmid(riff)` extracts the SMF from the RIFF `data` chunk.
- `_api()` loads user32/kernel32 via `ctypes`. On non-Windows platforms it raises `ClipboardError`.
- `_open()` retries `OpenClipboard` up to 10 times at 20 ms intervals, then raises `ClipboardError` ("busy").

Clipboard blocks can be larger than their data (`GlobalSize` rounds up), so the SMF reader relies on the file's own chunk lengths. Copying *to* Sonar is not possible: Sonar pastes from its internal copy and ignores other programs' clipboard data.

## Typical flows

**Paste from Sonar**: `clipboard.get_midi()` → `midi_file.import_pattern(data, seq.to_dict())` → `seq.load_dict(pattern)`. The editor shows the returned summary.

**Export**: `midi_file.export(seq, dir, bars, stamp)` produces a `.mid` file to drag into a Cakewalk track.

**Playback**: Cakewalk clock → `Sequencer.on_clock` → Note On/Off → the sequencer cable, recorded by a Cakewalk track.
