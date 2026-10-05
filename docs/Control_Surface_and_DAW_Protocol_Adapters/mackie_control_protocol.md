# mackie_control_protocol

The `mackie_control_protocol` module is the pure-protocol layer for talking to Cakewalk/SONAR in Mackie Control Universal (MCU) mode. It consists of two files:

- `src/apc40sonar/mcu.py` – encodes and decodes raw MIDI: buttons, faders, V-pots, rings, jog, meters, LED states.
- `src/apc40sonar/mcu_display.py` – decodes what Cakewalk writes to the MCU displays: the 2×56 LCD (SysEx) and the 7-segment timecode/assignment digits (CC).

Neither file opens a port or does any I/O. They build and parse tuples/sequences of ints. Port handling lives in [midi_io](../Platform_Foundation_(Config,_Logging,_MIDI_I_O)/midi_io.md), and orchestration lives in [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md) (`Engine`). The sibling adapters are [apc40_device](apc40_device.md) (hardware side) and [c4_surface](c4_surface.md) (Command 4 surface protocol). The decoded display text is consumed by the on-screen HUD, see [hud](../Companion_UI_Windows/hud.md).

Authority for the message set is `docs/mcu-mapping.md` in the repository (the standard MCU message set as implemented by Cakewalk's Mackie Control surface in Universal mode).

## Architecture

```mermaid
graph LR
    APC[APC40 hardware<br/>apc40_device] -->|events| ENG[Engine]
    ENG -->|encode| MCU[mcu.py<br/>builders]
    MCU -->|raw MIDI| PORT[MCU virtual port<br/>midi_io] --> DAW[Cakewalk]
    DAW -->|raw MIDI / SysEx| PORT
    PORT --> DEC[mcu.decode]
    DEC --> ENG
    DEC -->|sysex| LCD[mcu_display.LcdBuffer]
    DEC -->|CC 64-75| SEG[mcu_display.SevenSeg]
    ENG -->|ring, LED, meter| APC
    LCD --> HUD[HUD snapshot]
    SEG --> HUD
```

## mcu.py

### Constants
- `CHANNEL = 0`; faders use channels 0–8 (eight strips plus master, `FADER_MASTER_CHANNEL = 8`).
- Note numbers: `NOTE_REC1`/`SOLO1`/`MUTE1`/`SELECT1`/`VPOT_PUSH1` (eight each, 0–39), assignment buttons (40–45), bank/channel/flip/global (46–52), F-keys (54+), modifiers M1–M4 (70–73), transport and navigation (80–101), fader touch (104–112).
- Cakewalk-specific aliases (`NOTE_CW_*`) cover buttons whose meaning differs in Cakewalk's own mode, e.g. Loop at 89, Home at 90, Track/Aux at 76/80, Undo/Redo at 82/83.
- CC numbers: V-pot rotation 16–23, ring LEDs 48–55, jog 60, timecode 64–75.
- Ring modes (`RING_MODE_SINGLE`/`PAN`/`VOLUME`/`CENTERED`), `RING_VALUE_MAX = 11`, meter levels (`METER_LEVEL_MAX = 0x0D`, overload set/clear `0x0E`/`0x0F`), LED velocities (`LED_OFF`, `LED_BLINK`, `LED_SOLID`).

### Encoders

| Function | Output |
|---|---|
| `note_on`, `note_off`, `control_change`, `pitch_bend` | Raw 3-byte tuples; values are masked to 7 bits, pitch bend clamped to 0–16383 |
| `button_press(note)` | Note On velocity 127 |
| `button_release(note)` | Real Note Off (0x80) |
| `cakewalk_release(note)` | Note On velocity 0 – the release Cakewalk actually honours |
| `jog(forward)` | CC 60, `0x01` forward / `0x41` back |
| `fader_from_7bit(ch, v)` | Scales APC40 0–127 to 14-bit Pitch Bend |
| `vpot_relative_value(delta)` / `vpot_delta(vpot, delta)` | Relative CC: +1..+63 = `0x01`–`0x3F`, −1..−63 = `0x41`–`0x7F`; clamped; `None` for 0 |
| `ring_byte` / `ring_message` | Packs ring byte: bit 6 LED, bits 5–4 mode, bits 3–0 value |
| `meter_message(strip, level)` | Channel Pressure `0xD0 <strip<<4 | level>` |

#### Press/release design
Button presses are a real Note On (velocity 127) and releases a real Note Off. This fixes an earlier prototype whose MIDIMonster `winmidi` backend could only emit Note On velocity 0, which Cakewalk counted as a second press and double-toggled.

Cakewalk's Mackie Control only dispatches status `0x90` to its button handler, so a real Note Off is silently dropped. That is harmless for ordinary buttons but breaks anything acted on at release: a held modifier stays stuck, and Loop (toggles on release) never toggles. `cakewalk_release` exists for those cases. Modifiers M1–M4 are only honoured under Cakewalk's default "Mackie Control" protocol; Universal protocol drops notes 70–73.

### Decoders

- `decode(message) -> DecodedMessage | None` parses raw MIDI into `kind` (`note_on`, `note_off`, `cc`, `pitch_bend`, `pressure`, `sysex`), `channel`, `number`, `value`, `raw`. Note On velocity 0 is normalised to `note_off`. Complete `F0…F7` SysEx becomes `sysex`; other system messages and unsupported types return `None`.
- `decode_ring(value) -> RingValue(mode, value, led)`.
- `decode_meter(value) -> MeterValue(strip, level)`.
- `led_state(velocity)` returns `"off"`, `"blink"` or `"solid"`: 0x7F is solid, odd values blink, and even values (including 0) are off.
- `ring_value_to_position(value)` scales a 0–11 ring value to an APC40 ring position 0–127.

```mermaid
flowchart TD
    A[raw message] --> B{len >= 2?}
    B -- no --> N[None]
    B -- yes --> C{status}
    C -- F0..F7 --> S[sysex]
    C -- other >=F0 --> N
    C -- 9x --> D{velocity > 0}
    D -- yes --> ON[note_on]
    D -- no --> OFF[note_off]
    C -- 8x --> OFF
    C -- Bx --> CC[cc]
    C -- Ex --> PB[pitch_bend 14-bit]
    C -- Dx --> PR[pressure]
    C -- else --> N
```

## mcu_display.py

The APC40 has no display, so this text feeds only the HUD. The decoders reflect Cakewalk's Mackie Control surface behaviour.

### LCD
- Layout: 2 lines × 56 characters, written by SysEx `F0 00 00 66 <dev> 12 <offset> <chars…> F7`, with `offset = line*56 + x`. Each line is 8 cells of 7 characters (6 text + separator), one per strip.
- `parse_lcd_sysex(raw)` returns `(offset, text)` or `None`. It accepts device bytes 0x10–0x17 (main 0x14, extender 0x15, C4 0x17) and command `0x12`, rejects offsets ≥ 112, and replaces non-printable bytes with spaces (`_printable`).
- `LcdBuffer` keeps the whole screen, because Cakewalk sends only the changed span. `apply(raw)` patches it (truncating at the buffer end) and returns whether the message was LCD text; `line(n)`, `cell(line, strip)` and `seen` read it back.
- `temp_message()` detects a centred whole-line message such as `Track 5: "Vocals"` (the text runs through the separator columns or matches `TRACK_MESSAGE_RE`) and returns it whitespace-normalised; otherwise `None`.
- `parse_track_message(text)` splits it into `("Track", 5, "Vocals")` (`Track` or `Bus`).

### 7-segment
- `decode_segment(value)` returns `(char, dot)`: bit 6 is the decimal point, bits 0–5 the character, with codes below 0x20 folded up by 0x40.
- `SevenSeg.apply(cc, value)` handles CC 64–73 (ten timecode digits; CC 73 is the leftmost) and CC 75/74 (left/right assignment characters). It returns `False` for other CCs.
- `timecode()` groups digits as 3/2/2/3 and joins non-empty groups with dots, giving e.g. `37.02.000` (BBT) or `1.02.03.04` (SMPTE).
- `assignment()` returns the two characters, e.g. `PN`.
- `strip_layout()` is true when the second assignment character carries a dot (channel-strip / flipped layout).

```mermaid
sequenceDiagram
    participant D as Cakewalk
    participant E as Engine
    participant M as mcu.decode
    participant L as LcdBuffer
    participant S as SevenSeg
    D->>E: SysEx (LCD span)
    E->>M: decode(raw)
    M-->>E: kind=sysex
    E->>L: apply(raw)
    D->>E: CC 64-75
    E->>M: decode(raw)
    M-->>E: kind=cc
    E->>S: apply(cc, value)
```

## Usage notes
- Outbound: APC40 events are translated by the engine into `button_press`/`button_release` (or `cakewalk_release`), `fader_from_7bit`, `vpot_delta`, and `jog`.
- Inbound: LED notes go through `led_state`; ring CCs through `decode_ring` and `ring_value_to_position`; meters through `decode_meter`; SysEx and 7-segment CCs into `LcdBuffer` and `SevenSeg`.
- Both modules are side-effect-free, so they are easy to unit test with literal byte sequences.
