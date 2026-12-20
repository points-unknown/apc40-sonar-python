# Notes Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A fourth mode (Scene 4) where the 8x5 pad grid plays plain MIDI notes at a fixed velocity, for finger-drumming.

**Architecture:** `Engine` gets a `"notes"` mode alongside `"sequencer"`. Pad press/release send Note On/Off through the existing sequencer output cable (new public `Sequencer.send`). Bank Up/Down page the 5-row window over 16 rows x 8 notes. Settings come from `config.py`; the HUD shows the velocity and note range.

**Tech Stack:** Python, pytest (`tests/test_engine.py` style: `make_engine`, `Recorder`).

**Spec:** `docs/superpowers/specs/2026-12-19-notes-mode-design.md`

## Global Constraints

- Velocity is fixed, default 100. No velocity knob, no levels.
- Default channel 10; default base note 0; notes above 127 are dark and silent.
- Bottom-left pad = lowest note; each row up adds 8; Bank Up = higher notes, Bank Down = lower.
- Pad colors: idle `apc.CLIP_GREEN`, held `apc.CLIP_RED` (the APC40 has no dim level, so the spec's "dim idle / bright held" becomes green / red).
- Notes mode needs the sequencer output: without it, `set_mode("notes")` toasts `"Notes: SEQ_OUT_PORT unavailable"` and stays put.
- Leaving the mode, or paging, sends Note Off for every held note (no stuck notes).
- Nothing is committed until the user says so (project preference): no commit steps below.

## Review Focus

- Pad pressed, then the mode switched before release: Note Off still goes out, once.
- Pad pressed, page changed, then released: Note Off is for the note that was pressed.
- Base note 120 (only 1 row of notes): paging stops at the one page; pads past 127 do nothing.
- Release of a pad that was never pressed in this mode (switched in while held): silent, no crash.
- Paging past the first/last page clamps, with no toast spam.

---

### Task 1: Config settings

**Files:**
- Modify: `src/apc40sonar/config.py` (docstring list near line 44, defaults dict near line 106, `Config` fields near line 169, `load_config` near line 384)
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `Config.notes_channel: int` (1-16, default 10), `Config.notes_velocity: int` (1-127, default 100), `Config.notes_base: int` (0-127, default 0), from env keys `NOTES_CHANNEL`, `NOTES_VELOCITY`, `NOTES_BASE`.

- [ ] **Step 1: Write failing tests** in `tests/test_config.py`: `test_notes_defaults` (missing env file gives 10 / 100 / 0) and `test_notes_settings_override_and_clamp` (`NOTES_CHANNEL=17 NOTES_VELOCITY=0 NOTES_BASE=200` gives 16 / 1 / 127; `NOTES_CHANNEL=2 NOTES_VELOCITY=90 NOTES_BASE=36` gives 2 / 90 / 36). Follow the style of `test_sequencer_settings_override_and_validation`.
- [ ] **Step 2: Run** `pytest tests/test_config.py -k notes -v`. Expected: FAIL (no attribute).
- [ ] **Step 3: Implement** the three fields, defaults-dict entries (`"10"`, `"100"`, `"0"`), clamped parsing with `_as_int` as `SEQ_CHANNEL` does, and three docstring lines under the SEQ_* block ("Notes mode (Scene 4)").
- [ ] **Step 4: Run** `pytest tests/test_config.py -v`. Expected: all PASS.

### Task 2: Notes mode in the engine (play, release, render)

**Files:**
- Modify: `src/apc40sonar/sequencer.py` (add method), `src/apc40sonar/engine.py`
- Test: `tests/test_engine_notes.py` (new)

**Interfaces:**
- Produces: `Sequencer.send(self, message: Sequence[int]) -> None` (public wrapper over `self._send`). `Engine.__init__` gains `notes_channel: int = 10`, `notes_velocity: int = 100`, `notes_base: int = 0`. Mode string `"notes"` on Scene 4 (`apc.NOTE_SCENE1 + 3`), toast `"Notes mode"`. `Engine._notes_note(track: int, row: int) -> int | None`: grid column `track` (0-7) and display row `row` (0 = top) to a MIDI note, or None past 127. `Engine._notes_page: int`.

- [ ] **Step 1: Write failing tests** in `tests/test_engine_notes.py`, building the engine with `make_engine(sequencer=sq.Sequencer(sent.append))` (import `make_engine` from `tests.test_engine` or copy it; check how `tests/test_engine_c4.py` does it and match). Tests, each pressing pads with `eng.on_apc_note(track, apc.NOTE_CLIP_ROW1 + row, 127)` (release with velocity 0):
  - `test_scene4_enters_notes_mode_and_lights_scene_led`: press `apc.NOTE_SCENE1 + 3`; `eng.mode == "notes"`.
  - `test_bottom_left_pad_is_the_base_note`: bottom row (`row = 4`), track 0 sends `(0x99, 0, 100)` then on release `(0x89, 0, 0)` with default base 0; track 7 bottom row is note 7; track 0 of the row above is note 8.
  - `test_base_and_channel_settings`: `notes_base=36, notes_channel=1` gives bottom-left `(0x90, 36, 100)`.
  - `test_pads_past_127_are_silent_and_dark`: base 120, page 0: only bottom row (notes 120-127) sound; row 3 pad press sends nothing and its LED is `CLIP_OFF`.
  - `test_idle_pads_green_and_held_pad_red`: after entering, the bottom-left pad LED is `CLIP_GREEN`; while held `CLIP_RED`; after release `CLIP_GREEN`.
  - `test_leaving_mode_releases_held_notes`: press a pad, `set_mode("tracking")`, assert exactly one Note Off was sent; releasing the pad afterwards sends nothing more.
  - `test_notes_mode_unavailable_without_sequencer`: engine with no sequencer stays in its mode after `set_mode("notes")`.
  - `test_clip_stop_row_is_dark_and_inert_in_notes_mode`.
  - `test_meters_do_not_draw_over_notes_grid`.
- [ ] **Step 2: Run** `pytest tests/test_engine_notes.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** in `sequencer.py` `Sequencer.send`. In `engine.py`: add `"notes"` to `MODES`, `MODE_SCENE`, `MODE_TOASTS`, `DEVICE_KNOB_TARGET` (`"c4"`); store the three settings and `_notes_page = 0`, `_notes_held: dict[tuple[int, int], tuple[int, int]]` (pad to (status-on, note)). Route grid presses in `on_apc_note` next to the sequencer branch (line ~635): in notes mode, a grid pad calls `_notes_pad(track, row, pressed)`, Clip Stop does nothing. `_notes_note` = `base + (page * rows + (rows - 1 - row)) * tracks + track`, None if > 127. `_notes_pad` sends Note On `(0x90 | (channel-1), note, velocity)` and records the pad in `_notes_held`; release pops it and sends `(0x80 | ..., note, 0)` for the *recorded* note, ignoring unknown pads; both re-render that pad. `_notes_release_all()` sends Note Off for everything held and clears it. `_render_notes()` draws all pads (dark where `_notes_note` is None) and darkens the Clip Stop row. In `set_mode`: refuse `"notes"` without `self.sequencer` (toast above); when leaving notes call `_notes_release_all()`; render notes on entry; draw meters again on leaving to a non-sequencer, non-notes mode; sequencer to notes and back must redraw the new grid. `_grid_meters` returns False in notes mode. Change the "Scenes 4-5: free" comment/branch so Scene 5 stays free.
- [ ] **Step 4: Run** `pytest tests/test_engine_notes.py tests/test_engine.py -v`. Expected: all PASS (existing mode tests unchanged).

### Task 3: Paging with Bank Up/Down

**Files:**
- Modify: `src/apc40sonar/engine.py`
- Test: `tests/test_engine_notes.py`

**Interfaces:**
- Consumes: Task 2's `_notes_page`, `_notes_note`, `_notes_release_all`, `_render_notes`.
- Produces: `Engine._notes_page_move(delta: int) -> None`; `Engine._notes_pages() -> int` = `ceil(ceil((128 - base) / tracks) / rows)`.

- [ ] **Step 1: Write failing tests:** `test_bank_up_pages_to_higher_notes` (default base 0: `apc.NOTE_UP` press, bottom-left pad now sends note 40, top-right 79; toast `"Notes 40-79"`); `test_bank_down_clamps_at_first_page_without_a_toast`; `test_pages_stop_at_the_last_row_of_notes` (base 0: 16 rows, 4 pages; fourth page shows only the bottom row, notes 120-127; one more Up press changes nothing); `test_paging_releases_held_notes`; `test_release_after_paging_sends_off_for_pressed_note` (hold a pad, page, release: exactly one Note Off for the original note); `test_left_right_arrows_do_nothing_in_notes_mode` (no note traffic, no toast).
- [ ] **Step 2: Run** `pytest tests/test_engine_notes.py -k "page or bank or arrows" -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `_notes_page_move` and `_notes_pages`; in `on_apc_note` handle `apc.NOTE_UP` (+1) / `apc.NOTE_DOWN` (-1) in notes mode beside the `SEQ_PAGE_MOVES` branch (line ~702), flashing the button like the sequencer does; swallow Left/Right in notes mode. Toast `f"Notes {first}-{last}"` only when the page actually changes. Clamp in `_render_notes` as `_clamp_seq_pages` does.
- [ ] **Step 4: Run** `pytest tests -q`. Expected: PASS.

### Task 4: HUD shows velocity and note range

**Files:**
- Modify: `src/apc40sonar/hud_state.py` (add `HudSnapshot` fields), `src/apc40sonar/hud_view.py` (`MODE_NAMES`, `bank_label`), `src/apc40sonar/engine.py` (`hud_snapshot`)
- Test: `tests/test_hud_view.py`

**Interfaces:**
- Consumes: Engine `_notes_page`, `notes_velocity`, `notes_channel`.
- Produces: `HudSnapshot.notes_velocity: int = 100`, `HudSnapshot.notes_range: str = ""` (e.g. `"0-39"`), `HudSnapshot.notes_channel: int = 10`.

- [ ] **Step 1: Write failing test** `test_notes_mode_bank_label_shows_velocity_range_and_channel`: a snapshot with `mode="notes", notes_velocity=100, notes_range="0-39", notes_channel=10` gives `bank_label(...) == "Notes | Vel 100 | Ch 10 | 0-39"`.
- [ ] **Step 2: Run** `pytest tests/test_hud_view.py -k notes -v`. Expected: FAIL.
- [ ] **Step 3: Implement:** the three snapshot fields, `"notes": "Notes"` in `MODE_NAMES`, a notes branch at the top of `bank_label`, and the engine filling the fields in `hud_snapshot` (range = lowest to highest sounding note on the current page). Update the `mode` comment in `HudSnapshot`.
- [ ] **Step 4: Run** `pytest tests -q`. Expected: PASS.

### Task 5: Startup wiring and docs

**Files:**
- Modify: `src/apc40sonar/__main__.py` (Engine construction near line 567; the "Scene 2 sequencer off" wording only if it now misleads), `README.md`, `TODO.md`, `devdocs/quick-reference.md`, `docs/manual.html`
- Test: manual (hardware), plus the full suite

**Interfaces:**
- Consumes: `Config.notes_channel`, `notes_velocity`, `notes_base` (Task 1); Engine kwargs (Task 2).

- [ ] **Step 1: Implement:** pass `notes_channel=cfg.notes_channel, notes_velocity=cfg.notes_velocity, notes_base=cfg.notes_base` to `Engine(...)`.
- [ ] **Step 2: Docs:** add a short plain "Notes mode (Scene 4)" section next to the Step Sequencer one in each doc above: the layout, Bank Up/Down paging, fixed velocity 100, the three settings, and that it uses the `APC40-SEQ` cable, so record it on a Cakewalk MIDI track the same way. State that the pads are not pressure sensitive.
- [ ] **Step 3: Run** `pytest tests -q`. Expected: all PASS.
- [ ] **Step 4: Give the user the hardware checklist** (do not mark anything as tested): Scene 4 lights and toasts; bottom-left pad plays note 0 (or `NOTES_BASE`) on channel 10 in Cakewalk's MIDI track; a drum synth responds; Bank Up/Down changes the range and the HUD; mode switch with a pad held leaves no stuck note; step sequencer and meters still work after switching back.
