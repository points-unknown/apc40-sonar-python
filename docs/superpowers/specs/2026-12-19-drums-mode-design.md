# Drums mode: the pad grid plays the Addictive Drums 2 kit (approved 2026-12-19)

- Scene 5. Scene 4 (plain Notes) is unchanged.
- The pads are the 32 pieces of the sequencer's "Addictive Drums 2 (32)" map, in lane order:
  bottom row = lanes 1-8, left to right, then up; the top row is dark.
- Behaves like Notes mode: fixed `NOTES_VELOCITY`, `NOTES_CHANNEL`, the `APC40-SEQ` cable,
  green pads, red while held, no stuck notes. Bank Select arrows do nothing.
- The HUD shows the last piece hit.

## Approaches
1. Fixed AD2 map on its own scene button (chosen).
2. Pads follow the sequencer's loaded drum map: works with other plug-ins, but the layout moves.
