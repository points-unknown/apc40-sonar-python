# midi_io

`src/apc40sonar/midi_io.py` is the MIDI I/O layer of apc40sonar. It is the **only** module that imports `python-rtmidi`. All other code refers to ports by *name* and never by raw index. On Windows, MIDI port indices change when devices or loopMIDI ports restart, so indices are not stable.

It belongs to the Platform Foundation group (see the [parent page](../Platform_Foundation_(Config,_Logging,_MIDI_I_O).md)). Its sibling is [configuration_and_logging](configuration_and_logging.md), which supplies the port names this module resolves.

## Port topology

| Port (configured name) | Direction | Role |
|---|---|---|
| `Akai APC40` | read + write | The physical device. Only this app uses it. |
| `APC40-IN` | app → Cakewalk | Write port. It is Cakewalk's surface *In* port. |
| `APC40-OUT` | Cakewalk → app | Read port. It is Cakewalk's surface *Out* port. |

```mermaid
flowchart LR
    APC[Akai APC40] <-->|read/write| APP[apc40sonar]
    APP -->|open_output APC40-IN| CW[Cakewalk]
    CW -->|open_input APC40-OUT| APP
    APP --- MIDIIO[midi_io.py]
    MIDIIO --- RT[python-rtmidi / WinMM]
```

## Components

### `MidiPorts`
A frozen dataclass holding a snapshot of the visible ports. It has two fields, `inputs: list[str]` and `outputs: list[str]`. The names have already had their index suffix stripped.

### `strip_index(name)`
python-rtmidi's WinMM backend appends `" <index>"` to port names, for example `"Akai APC40 3"`. This function removes a trailing space followed by digits and leaves any other name unchanged. Both sides of every name comparison go through it.

### `list_ports()`
Creates temporary `MidiIn` and `MidiOut` objects, reads their port lists, normalizes the names and returns a `MidiPorts`. It opens no ports. The temporary objects are always deleted, even if an error occurs.

### `resolve_index(names, wanted)`
Maps a configured name to an index in `names`. The rules are applied in this order:
1. An exact match wins. It is case-insensitive and ignores the index suffix.
2. If there is no exact match, a substring match is accepted only when it is unique.
3. Otherwise it raises `LookupError`. The message lists the available ports. The usual cause is that loopMIDI is not running.

The index it returns is relative to the raw list passed in. Normalization does not change the order, so the index stays valid for rtmidi.

### `_open(factory, wanted, client_name, **open_kwargs)`
This is the internal helper. It builds an rtmidi object, resolves the name against that object's own `get_ports()` and calls `open_port`. If resolving or opening fails, it deletes the object and re-raises, so nothing leaks.

### `open_output(name, client_name="apc40sonar")`
Opens the named output port and returns a `rtmidi.MidiOut`.

### `open_input(name, client_name="apc40sonar", *, ignore_sysex=True, ignore_timing=True, ignore_active_sense=True)`
Opens the named input port and returns a `rtmidi.MidiIn`. It then calls `ignore_types(...)` with the three flags. By default SysEx, timing and active-sense messages are filtered out, so only Note, CC and Pitch-Bend messages arrive. Set a flag to `False` to receive that message type when diagnosing a problem.

> Because SysEx is ignored by default, MCU LCD text is not delivered on a default input. Code that needs SysEx, such as the display parsers in [Control_Surface_and_DAW_Protocol_Adapters](../Control_Surface_and_DAW_Protocol_Adapters.md), must pass `ignore_sysex=False`.

### `print_ports(stream=sys.stdout)`
Prints the available ports and returns the `MidiPorts`. The output looks like this:

```
MIDI OUT devices: N
  0: name
...

MIDI IN devices: M
  0: name
```

## Name resolution flow

```mermaid
flowchart TD
    A[open_input / open_output name] --> B[_open: create rtmidi object]
    B --> C[get_ports]
    C --> D[resolve_index]
    D -->|exact casefold match| G[open_port index]
    D -->|unique substring| G
    D -->|none or ambiguous| E[LookupError with available ports]
    G -->|ok| H[return open port]
    G -->|exception| F[del object, re-raise]
    E --> F
```

## Usage in the system

The application entrypoint (see [Application_Core_and_Orchestration](../Application_Core_and_Orchestration.md) and [app_entrypoint](../Application_Core_and_Orchestration/app_entrypoint.md)) loads the port names from `Config`, as described in [configuration_and_logging](configuration_and_logging.md). It then calls `open_input` and `open_output` to connect the APC40 device and the Cakewalk virtual ports. The `list_ports` and `print_ports` functions support a port-listing diagnostic. The opened rtmidi handles are used by the adapters in [Control_Surface_and_DAW_Protocol_Adapters](../Control_Surface_and_DAW_Protocol_Adapters.md).

## Notes for maintainers

- Keep all `rtmidi` imports in this file.
- `LookupError` is the expected failure when ports are missing. Callers should catch it and show the message, which already lists the available ports.
- The module depends on the WinMM backend's index-suffix behavior. Other backends that return plain names are still handled, because `strip_index` leaves those names unchanged. A name that legitimately ends in a space and digits would be stripped too.
- Each `open_*` call creates its own rtmidi client with `client_name`. On Windows this name does not appear in the port list.
