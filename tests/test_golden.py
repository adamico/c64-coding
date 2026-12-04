"""Goldens: a Scenario's screen must match its Golden, and only `c64 golden` writes them."""
import struct
import zlib

from c64 import png
from conftest import c64

GOLDEN_SCENARIOS = '''
from c64 import Session


def scenario_shows_hello(s: Session):
    s.run_until("exec", "done")
    s.assert_golden("hello")
'''


def with_golden_scenario(app):
    (app / "scenarios" / "screens.py").write_text(GOLDEN_SCENARIOS)
    return app


def test_c64_golden_writes_the_golden_that_c64_test_then_matches(hello):
    with_golden_scenario(hello)

    written = c64("golden", "screens", cwd=hello)

    assert written.returncode == 0, written.stdout + written.stderr
    golden = hello / "goldens" / "hello.png"
    assert golden.read_bytes().startswith(b"\x89PNG")
    assert "goldens/hello.png" in written.stdout

    tested = c64("test", "screens", cwd=hello)

    assert tested.returncode == 0, tested.stdout + tested.stderr
    assert "pass  screens.scenario_shows_hello" in tested.stdout


def write_rgb_png(path, width, height, rows):
    """An 8-bit RGB PNG, written independently of the Toolkit (alpha dropped)."""
    channels = len(rows[0]) // width
    rows = [b"".join(row[x * channels:x * channels + 3] for x in range(width)) for row in rows]
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    raw = b"".join(b"\0" + row for row in rows)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def test_a_screen_differing_from_its_golden_by_one_pixel_fails(hello):
    with_golden_scenario(hello)
    assert c64("golden", "screens", cwd=hello).returncode == 0
    golden = hello / "goldens" / "hello.png"
    width, height, rows = png.decode(golden)
    row = bytearray(rows[100])
    row[200 * len(row) // width] ^= 0xFF  # the red of pixel (200, 100)
    rows[100] = bytes(row)
    write_rgb_png(golden, width, height, rows)

    result = c64("test", "screens", cwd=hello)

    assert result.returncode != 0
    assert "fail  screens.scenario_shows_hello" in result.stdout
    assert "1 pixel differs, the first at (200, 100)" in result.stdout
    assert "goldens/hello.png" in result.stdout


GOLDEN_WRITING_ENVIRONMENT = {  # what a stray variable might try
    "WRITE_GOLDEN_PNGS": "make-golden",
    "C64_GOLDEN": "write",
    "C64_GOLDENS": "write",
    "GOLDEN": "1",
    "UPDATE_GOLDENS": "1",
}


def test_a_missing_golden_fails_and_names_c64_golden(hello):
    with_golden_scenario(hello)

    result = c64("test", "screens", cwd=hello)

    assert result.returncode != 0
    assert "fail  screens.scenario_shows_hello: no Golden goldens/hello.png" in result.stdout
    assert "c64 golden" in result.stdout


def test_c64_test_never_writes_goldens_whatever_the_environment_holds(hello):
    with_golden_scenario(hello)

    result = c64("test", "screens", cwd=hello, env=GOLDEN_WRITING_ENVIRONMENT)

    assert "fail  screens.scenario_shows_hello" in result.stdout
    assert not (hello / "goldens").exists()


def test_c64_test_leaves_a_differing_golden_alone(hello):
    with_golden_scenario(hello)
    golden = hello / "goldens" / "hello.png"
    golden.parent.mkdir()
    write_rgb_png(golden, 1, 1, [b"\0\0\0"])

    result = c64("test", "screens", cwd=hello, env=GOLDEN_WRITING_ENVIRONMENT)

    assert "fail  screens.scenario_shows_hello" in result.stdout
    assert "size 384x272 is not 1x1" in result.stdout
    assert png.decode(golden)[:2] == (1, 1)


FAILING_GOLDEN_SCENARIOS = '''
from c64 import Session


def scenario_shoots_then_fails(s: Session):
    s.run_until("exec", "done")
    s.assert_golden("broken")
    assert False, "failed after its screenshot"
'''


def test_c64_golden_writes_no_golden_for_a_scenario_that_fails(hello):
    (hello / "scenarios" / "broken.py").write_text(FAILING_GOLDEN_SCENARIOS)

    result = c64("golden", "broken", cwd=hello)

    assert result.returncode != 0
    assert "fail  broken.scenario_shoots_then_fails" in result.stdout
    assert not (hello / "goldens" / "broken.png").exists()
