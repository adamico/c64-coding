"""The Session's frames, input, screenshots and snapshots.

Each test boots the frames fixture .prg, which counts video frames and
records the joystick and the last key, and drives it as a Scenario would.
"""
from c64 import FIRE, UP, Verdict, png, run, snapshot


def test_running_n_frames_advances_the_frame_counter_by_n(frames_build):
    prg, symbols = frames_build
    seen = []

    def scenario(s):
        s.run_until("exec", "loop")
        before = s.read_byte("frames")
        s.run_frames(7)
        seen.append(s.read_byte("frames") - before)

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS
    assert seen == [7]


def test_a_held_joystick_reaches_the_app_until_released(frames_build):
    # CIA 1 port A reads control port 2 active-low: bit 0 up, bit 4 fire.
    prg, symbols = frames_build
    seen = []

    def scenario(s):
        s.run_until("exec", "loop")
        s.run_frames(2)
        seen.append(s.read_byte("joy") & 0x1F)
        s.joystick(UP | FIRE)
        s.run_frames(2)
        seen.append(s.read_byte("joy") & 0x1F)
        s.run_frames(2)
        seen.append(s.read_byte("joy") & 0x1F)  # still held
        s.joystick(0)
        s.run_frames(2)
        seen.append(s.read_byte("joy") & 0x1F)

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS
    assert seen == [0x1F, 0x0E, 0x0E, 0x1F]


def test_pressed_keys_reach_the_app_in_order(frames_build):
    # The App stores the last key the KERNAL read (PETSCII) under `key`.
    prg, symbols = frames_build
    seen = []

    def scenario(s):
        s.run_until("exec", "loop")
        for text in ("a", "1", "\n", "q r"):
            s.press_keys(text)
            s.run_frames(len(text) + 2)
            seen.append(s.read_byte("key"))

    assert run(prg, scenario, symbols=symbols).verdict is Verdict.PASS
    assert seen == [0x41, 0x31, 0x0D, 0x52]


def test_a_screenshot_is_a_png_of_a_fully_drawn_frame(frames_build, tmp_path):
    # The App changes the border colour below the visible screen, once a
    # frame.  A frame caught half drawn, here halfway down the screen, would
    # show this frame's colour at the top and the last frame's at the bottom.
    prg, symbols = frames_build
    shots = []

    def scenario(s):
        s.run_until("exec", "loop")
        s.run_until("exec", "mid_screen")
        shots.append(s.screenshot("mid_screen.png"))

    assert run(prg, scenario, symbols=symbols, output_dir=tmp_path).verdict is Verdict.PASS
    assert shots == [tmp_path / "mid_screen.png"]
    width, height, rows = png.decode(shots[0])
    assert (width, height) == (384, 272)  # PAL, with the border
    border = {row[:3] for row in (rows[0], rows[height // 2], rows[-1])}
    assert len(border) == 1, f"border colours {sorted(b.hex() for b in border)}"


def test_a_screenshot_shows_what_the_app_has_just_drawn(hello_build, tmp_path):
    # The hello App puts an "H" in the top-left character cell, where the
    # boot screen has a space; the PNG must show the frame drawn after that,
    # not an earlier one.
    prg, symbols = hello_build
    shots = []

    def scenario(s):
        s.run_until("exec", "done")
        shots.append(s.screenshot("h.png"))

    assert run(prg, scenario, symbols=symbols, output_dir=tmp_path).verdict is Verdict.PASS
    width, height, rows = png.decode(shots[0])
    channels = len(rows[0]) // width
    left, top = 32, 35  # the PAL border around the 320x200 text screen
    cell = {
        bytes(rows[y][x * channels:(x + 1) * channels])
        for y in range(top, top + 8) for x in range(left, left + 8)
    }
    assert len(cell) == 2, f"top-left cell colours {sorted(c.hex() for c in cell)}"


def test_a_snapshot_includes_the_reu_contents_when_the_run_has_an_reu(frames_build, tmp_path):
    prg, symbols = frames_build
    saved = []

    def scenario(s):
        s.run_until("exec", "loop")
        saved.append(s.snapshot("machine.vsf"))

    assert run(prg, scenario, symbols=symbols, output_dir=tmp_path, reu_kb=256).verdict is Verdict.PASS
    assert saved == [tmp_path / "machine.vsf"]
    assert len(snapshot.reu_contents(saved[0])) == 256 * 1024


def test_a_snapshot_without_an_reu_has_no_reu_contents(frames_build, tmp_path):
    prg, symbols = frames_build
    saved = []

    def scenario(s):
        s.run_until("exec", "loop")
        saved.append(s.snapshot("machine.vsf"))

    assert run(prg, scenario, symbols=symbols, output_dir=tmp_path).verdict is Verdict.PASS
    assert snapshot.reu_contents(saved[0]) is None
