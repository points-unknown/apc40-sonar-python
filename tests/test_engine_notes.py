"""Engine tests for Notes mode (Scene 4): the pad grid plays plain MIDI notes."""

from __future__ import annotations

from apc40sonar import apc40 as apc
from apc40sonar import sequencer as sq

from test_engine import clip_stop_state, grid_state, make_engine

ON = 0x99  # Note On, channel 10
OFF = 0x89


def notes_engine(**kwargs):
    sent: list[tuple[int, ...]] = []
    seq = sq.Sequencer(lambda message: sent.append(tuple(message)))
    eng, rec, out = make_engine(sequencer=seq, **kwargs)
    eng.set_mode("notes")
    sent.clear()
    return eng, rec, sent


def pad(eng, track, row, pressed=True):
    eng.on_apc_note(track, apc.NOTE_CLIP_ROW1 + row, 127 if pressed else 0)


def toasts(eng):
    return [text for _, text in eng._toasts]


def test_scene4_enters_notes_mode():
    sent: list = []
    eng, rec, _ = make_engine(sequencer=sq.Sequencer(sent.append))
    eng.on_apc_note(0, apc.NOTE_SCENE1 + 3, 127)
    assert eng.mode == "notes"
    assert "Notes mode" in toasts(eng)


def test_bottom_left_pad_is_the_base_note():
    eng, rec, sent = notes_engine()
    pad(eng, 0, 4)
    pad(eng, 0, 4, False)
    assert sent == [(ON, 0, 100), (OFF, 0, 0)]


def test_notes_rise_left_to_right_and_8_per_row_up():
    eng, rec, sent = notes_engine()
    pad(eng, 7, 4)
    pad(eng, 0, 3)
    assert sent == [(ON, 7, 100), (ON, 8, 100)]


def test_base_and_channel_settings():
    eng, rec, sent = notes_engine(notes_base=36, notes_channel=1, notes_velocity=90)
    pad(eng, 0, 4)
    assert sent == [(0x90, 36, 90)]


def test_pads_past_127_are_silent_and_dark():
    eng, rec, sent = notes_engine(notes_base=120)
    pad(eng, 0, 4)
    pad(eng, 0, 3)  # would be note 128
    pad(eng, 0, 4, False)
    assert sent == [(ON, 120, 100), (OFF, 120, 0)]
    state = grid_state(rec, 0)
    assert state[5] == apc.CLIP_GREEN
    assert state[4] == apc.CLIP_OFF


def test_idle_pads_green_and_held_pad_red():
    eng, rec, sent = notes_engine()
    assert grid_state(rec, 0)[5] == apc.CLIP_GREEN
    pad(eng, 0, 4)
    assert grid_state(rec, 0)[5] == apc.CLIP_RED
    pad(eng, 0, 4, False)
    assert grid_state(rec, 0)[5] == apc.CLIP_GREEN


def test_leaving_mode_releases_held_notes_once():
    eng, rec, sent = notes_engine()
    pad(eng, 0, 4)
    eng.set_mode("tracking")
    pad(eng, 0, 4, False)
    assert sent == [(ON, 0, 100), (OFF, 0, 0)]


def test_notes_mode_unavailable_without_sequencer():
    eng, rec, _ = make_engine()
    eng.set_mode("notes")
    assert eng.mode == "tracking"
    assert "Notes: SEQ_OUT_PORT unavailable" in toasts(eng)


def test_clip_stop_row_is_dark_and_inert():
    eng, rec, sent = notes_engine()
    eng.on_apc_note(0, apc.NOTE_CLIP_STOP, 127)
    eng.on_apc_note(0, apc.NOTE_CLIP_STOP, 0)
    assert sent == []
    assert clip_stop_state(rec, 0) == apc.CLIP_OFF


def test_meters_do_not_draw_over_the_notes_grid():
    eng, rec, sent = notes_engine()
    before = len(rec.apc_msgs)
    eng._meter_level[0] = 7
    eng._render_meter_bar(0)
    assert len(rec.apc_msgs) == before
    assert grid_state(rec, 0)[5] == apc.CLIP_GREEN


def test_release_of_a_pad_never_pressed_here_is_silent():
    eng, rec, sent = notes_engine()
    pad(eng, 3, 2, False)
    assert sent == []


def test_switching_to_sequencer_and_back_redraws_the_notes_grid():
    eng, rec, sent = notes_engine()
    eng.set_mode("sequencer")
    eng.set_mode("notes")
    assert grid_state(rec, 0)[5] == apc.CLIP_GREEN


# --- paging (Bank Up / Down) ---------------------------------------------


def press(eng, note):
    eng.on_apc_note(0, note, 127)
    eng.on_apc_note(0, note, 0)


def test_bank_up_pages_to_higher_notes():
    eng, rec, sent = notes_engine()
    press(eng, apc.NOTE_UP)
    pad(eng, 0, 4)
    pad(eng, 7, 0)
    assert sent == [(ON, 40, 100), (ON, 79, 100)]
    assert "Notes 40-79" in toasts(eng)


def test_bank_down_clamps_at_first_page_without_a_toast():
    eng, rec, sent = notes_engine()
    before = len(toasts(eng))
    press(eng, apc.NOTE_DOWN)
    assert len(toasts(eng)) == before


def test_pages_stop_at_the_last_row_of_notes():
    eng, rec, sent = notes_engine()
    for _ in range(6):
        press(eng, apc.NOTE_UP)
    assert eng._notes_page == 3
    pad(eng, 0, 4)
    pad(eng, 0, 3)
    assert sent == [(ON, 120, 100)]
    assert "Notes 120-127" in toasts(eng)


def test_paging_releases_held_notes():
    eng, rec, sent = notes_engine()
    pad(eng, 0, 4)
    press(eng, apc.NOTE_UP)
    assert sent == [(ON, 0, 100), (OFF, 0, 0)]


def test_release_after_paging_sends_no_second_off():
    eng, rec, sent = notes_engine()
    pad(eng, 0, 4)
    press(eng, apc.NOTE_UP)
    pad(eng, 0, 4, False)
    assert sent == [(ON, 0, 100), (OFF, 0, 0)]


def test_left_right_arrows_do_nothing():
    eng, rec, sent = notes_engine()
    before = len(toasts(eng))
    press(eng, apc.NOTE_LEFT)
    press(eng, apc.NOTE_RIGHT)
    assert sent == []
    assert len(toasts(eng)) == before
    assert eng._notes_page == 0
