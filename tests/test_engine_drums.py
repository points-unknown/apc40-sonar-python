"""Engine tests for Drums mode (Scene 5): the pads play the Addictive Drums 2 kit."""

from __future__ import annotations

from apc40sonar import apc40 as apc
from apc40sonar import sequencer as sq

from test_engine import grid_state, make_engine
from test_engine_notes import OFF, ON, pad, press, toasts


def drums_engine(**kwargs):
    sent: list[tuple[int, ...]] = []
    seq = sq.Sequencer(lambda message: sent.append(tuple(message)))
    eng, rec, _ = make_engine(sequencer=seq, **kwargs)
    eng.set_mode("drums")
    sent.clear()
    return eng, rec, sent


def test_scene5_enters_drums_mode():
    sent: list = []
    eng, _, _ = make_engine(sequencer=sq.Sequencer(sent.append))
    eng.on_apc_note(0, apc.NOTE_SCENE1 + 4, 127)
    assert eng.mode == "drums"
    assert "Drums mode" in toasts(eng)


def test_pads_follow_the_addictive_drums_lane_order_from_the_bottom():
    eng, _, sent = drums_engine()
    for track, row in ((0, 4), (1, 4), (0, 3), (7, 1)):
        pad(eng, track, row)
    # kick, snare, HH pedal, cymbal 4
    assert sent == [(ON, 36, 100), (ON, 38, 100), (ON, 48, 100), (ON, 89, 100)]


def test_top_row_is_dark_and_silent():
    eng, rec, sent = drums_engine()
    pad(eng, 0, 0)
    assert sent == []
    state = grid_state(rec, 0)
    assert state[1] == apc.CLIP_OFF
    assert state[5] == apc.CLIP_GREEN


def test_channel_and_velocity_settings_apply():
    eng, _, sent = drums_engine(notes_channel=1, notes_velocity=90, notes_base=60)
    pad(eng, 0, 4)
    assert sent == [(0x90, 36, 90)]  # the base note does not move the kit


def test_arrows_do_not_page_the_kit():
    eng, _, sent = drums_engine()
    for note in (apc.NOTE_UP, apc.NOTE_DOWN, apc.NOTE_LEFT, apc.NOTE_RIGHT):
        press(eng, note)
    pad(eng, 0, 4)
    assert sent == [(ON, 36, 100)]


def test_switching_between_notes_and_drums_releases_held_pads():
    eng, _, sent = drums_engine()
    pad(eng, 0, 4)
    eng.set_mode("notes")
    pad(eng, 0, 4)
    eng.set_mode("drums")
    assert sent == [(ON, 36, 100), (OFF, 36, 0), (ON, 0, 100), (OFF, 0, 0)]


def test_hud_shows_the_last_piece_hit():
    eng, _, _ = drums_engine()
    assert eng.hud_snapshot().drum_name == ""
    pad(eng, 1, 4)
    pad(eng, 1, 4, False)
    assert eng.hud_snapshot().drum_name == "Snare"


def test_drums_mode_unavailable_without_sequencer():
    eng, _, _ = make_engine()
    eng.set_mode("drums")
    assert eng.mode == "tracking"
    assert "Drums: SEQ_OUT_PORT unavailable" in toasts(eng)
