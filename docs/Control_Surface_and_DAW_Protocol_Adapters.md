# Control_Surface_and_DAW_Protocol_Adapters

## Purpose

This module holds the protocol adapters that sit between the Akai APC40 hardware and Cakewalk/SONAR. Each adapter is pure protocol. None of them opens a MIDI port. They build and parse tuples of ints, so unit tests can run on literal byte sequences. Port handling lives in `midi_io`, and the `Engine` does the orchestration.

The module covers three protocols:

- **APC40 hardware side** (`apc40.py`, `lightshow.py`). It encodes note, CC and SysEx messages for the controller's LEDs and rings. It also supplies the startup and exit animations.
- **Mackie Control Universal (MCU) side** (`mcu.py`, `mcu_display.py`). It encodes button, fader, V-pot and jog messages for Cakewalk. It decodes the LED, ring and meter feedback, the LCD text and the 7-segment digits that Cakewalk sends back.
- **Mackie C4 side** (`c4.py`). It presents the app to Cakewalk as a second control surface. The APC40's Device Control knobs drive the C4's first V-pot row, which Cakewalk binds to the selected plug-in's parameters. The module also decodes the C4 LCD banner and names.

## Architecture

```mermaid
graph LR
    HW[(APC40 hardware)] <-->|MIDI| APC["apc40_device<br/>apc40.py / lightshow.py"]
    APC <--> ENG[Engine]
    ENG <-->|encode / decode| MCU["mackie_control_protocol<br/>mcu.py / mcu_display.py"]
    ENG <-->|encode / decode| C4["c4_surface<br/>c4.py"]
    MCU <-->|MCU virtual port| DAW[Cakewalk / SONAR]
    C4 <-->|C4 virtual port| DAW
    MCU -->|LCD, 7-segment| HUD[HUD]
    C4 -->|banner, labels, values| HUD
```

The `Engine` translates between the three protocols:

```mermaid
sequenceDiagram
    participant HW as APC40
    participant E as Engine
    participant M as MCU adapter
    participant C as C4 adapter
    participant CW as Cakewalk
    HW->>E: button / fader / knob event
    E->>M: button_press, fader_from_7bit, vpot_delta
    M->>CW: raw MCU MIDI
    E->>C: vpot_delta(row, col), click(SLOT_UP)
    C->>CW: raw C4 MIDI
    CW-->>E: LED / ring / meter, LCD SysEx
    E->>HW: Apc40Output (de-duplicated LED and ring writes)
```

Key design points:

- Cakewalk's MCU and C4 handlers differ in how they treat button releases. Each adapter has its own release encoding for this (`cakewalk_release` in MCU, Note On velocity 0 in C4).
- `Apc40Output` caches the last value sent for each control and suppresses repeats. `force=True` bypasses the cache.
- The `mcu.py` and `c4.py` decoders share the same text and ring conventions. Both keep a diff-patched LCD buffer, because Cakewalk sends only the changed span.

## Core components

| Component | Source | Documentation |
|---|---|---|
| APC40 hardware adapter (address maps, SysEx introduction, `Apc40Output`, lightshow) | `apc40.py`, `lightshow.py` | [apc40_device](<Control_Surface_and_DAW_Protocol_Adapters/apc40_device.md>) |
| Mackie Control protocol (encoders, decoders, LCD and 7-segment display decoding) | `mcu.py`, `mcu_display.py` | [mackie_control_protocol](<Control_Surface_and_DAW_Protocol_Adapters/mackie_control_protocol.md>) |
| Mackie C4 surface (handshake, V-pot grid, plug-in navigation, `C4Display`) | `c4.py` | [c4_surface](<Control_Surface_and_DAW_Protocol_Adapters/c4_surface.md>) |

## Related modules

- Port handling is in `Platform_Foundation_(Config,_Logging,_MIDI_I_O)`.
- The `Engine` and the startup and exit wiring are in `Application_Core_and_Orchestration`.
- The decoded LCD and 7-segment text is shown by `Companion_UI_Windows` (HUD).