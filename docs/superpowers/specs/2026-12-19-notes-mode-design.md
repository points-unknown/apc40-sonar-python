# Notes mode: the pad grid as a plain MIDI note keyboard

## Intent
A fourth mode (Scene 4) where the 8x5 clip grid just plays MIDI notes live, mainly to
finger-drum a drum kit. Like the Step Sequencer but with no steps and no clock.

## Goals
- Pad press = Note On, release = Note Off, on the existing sequencer output cable
  (`SEQ_OUT_PORT`), so Cakewalk records it with no new port.
- Every note goes out at one fixed velocity, default 100 (the APC40 pads are not
  velocity sensitive). No velocity levels, no velocity knob.
- Layout: bottom-left pad = lowest note, notes rise left to right, each row up adds 8.
  Bank Select Up/Down pages the 5-row window; a toast shows the note range.
- Pad colors: green when idle, red while held (the APC40 pads have no dim level). Pads past note 127 stay dark.
- The HUD shows the fixed velocity level (default 100) while in Notes mode.
- MIDI channel and base note are settings; default channel 10 (drums), base note 0.

## Non-goals
- Velocity control, scales/key layouts, chords, recording or looping inside the app.
- Touching any other mode's buttons.

## Constraints
- MIDI has 128 notes, so 8 columns x 16 rows covers the whole range. A literal
  8x24 (192 notes) cannot exist; the pager stops at the last row with notes.
- Mode switches and leaving the mode must release any held notes (no stuck notes).
- Scene 4 LED shows the mode like Scenes 1-3.

## Approaches considered
1. New mode in the engine reusing the sequencer's output and the page-arrow code (chosen).
2. A separate app or output port: more setup in Cakewalk for no gain.
3. A sequencer lane-map view (pads trigger the drum map's lanes instead of
   consecutive notes): useful later, but the user asked for plain notes.

## Left to the builder
Exact pad colors, toast wording, setting names, test layout, docs/HUD/manual updates.
