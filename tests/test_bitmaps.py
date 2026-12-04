"""Bitmaps: `c64 build` converts a full-screen PNG into bitmap, screen and colour data."""
import pytest

from conftest import c64, copy_app
from pictures import write_png


def picture(width, cells=None, fill="k"):
    """Rows of a `width`x200 picture of `fill`, with {(x, y): "pixels"} drawn in."""
    rows = [[fill] * width for _ in range(200)]
    for (x, y), pixels in (cells or {}).items():
        rows[y][x:x + len(pixels)] = pixels
    return ["".join(row) for row in rows]


def memory(app, label, length):
    """`length` bytes of the built program at `label`, read from the .prg via the VICE label file."""
    from c64 import read_symbols

    prg = (app / "build" / "bitmap.prg").read_bytes()
    address = read_symbols(app / "build" / "bitmap.lbl")[label]
    load = prg[0] | prg[1] << 8
    return prg[2 + address - load:2 + address - load + length]


def configure(app, table, layout='title = "$2000"'):
    """Replace the fixture's [layout] and [assets.title] settings."""
    (app / "c64.toml").write_text(
        '[app]\nname = "bitmap"\n\n[tools]\n64tass = "1.60.3243"\n\n'
        f'[layout]\n{layout}\n\n[assets.title]\nkind = "bitmap"\n{table}\n'
        "\n[test]\ncycle_limit = 200000000\n"
    )


def checkerboard(x, y):
    """A hires picture: every cell has its own pair of colours, in a pattern of its own."""
    cx, cy = x // 8, y // 8
    colours = "kwrcbyg"
    if (x + y * (cx % 3 + 1)) % 3:
        return colours[(cx + 2 * cy) % 7]
    return colours[(cx + 2 * cy + 1 + cx % 5) % 7]


def stripes(x, y):
    """A 160x200 multicolour picture: black background and 3 colours of each cell's own."""
    cx, cy = x // 4, y // 8
    i = (x + y // 2) % 4
    return "k" if i == 0 else "wrcbyg"[(cx + cy + i) % 6]


def screen_of(shot):
    """The 320x200 bitmap area of a PAL screenshot, as rows of (r, g, b)."""
    from c64 import png

    width, _, rows = png.decode(shot)
    channels = len(rows[0]) // width
    return [[tuple(rows[35 + y][(32 + x) * channels:(32 + x) * channels + 3]) for x in range(320)]
            for y in range(200)]


@pytest.fixture
def bitmap(tmp_path):
    return copy_app("bitmap", tmp_path)


def test_a_multicolour_png_becomes_bitmap_screen_and_colour_data_at_their_labels(bitmap):
    # Cell (0, 0) has all four colours in its top row; cell (1, 0) one colour in its last row.
    write_png(bitmap / "assets" / "title.png",
              picture(160, {(0, 0): "kwrc", (4, 7): "yyyy"}))

    result = c64("build", cwd=bitmap)

    assert result.returncode == 0, result.stderr
    labels = (bitmap / "build" / "bitmap.lbl").read_text()
    for line in ("al 2000 .title", "al 2000 .title_bitmap", "al c00 .title_screen",
                 "al 3f40 .title_colours"):
        assert line in labels, labels
    # pairs: 00 background (black), 01 screen high nibble, 10 screen low nibble, 11 colour RAM
    assert memory(bitmap, "title_bitmap", 16) == bytes([0b00_01_10_11]) + bytes(14) + bytes([0x55])
    assert memory(bitmap, "title_screen", 3) == bytes([0x12, 0x70, 0x00])  # white/red, yellow
    assert memory(bitmap, "title_colours", 2) == bytes([3, 0])  # cyan
    include = (bitmap / "build" / "assets" / "assets.asm").read_text()
    assert "title_background = 0" in include
    assert "title_multicolour = 1" in include
    assert f"title_d018 = {0x30 | 0x08}" in include  # screen at $0c00, bitmap at $2000


def assert_build_fails(app, *fragments):
    result = c64("build", cwd=app)
    assert result.returncode != 0, result.stdout
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr
    assert not (app / "build" / "bitmap.prg").exists()


def test_a_multicolour_cell_over_its_colour_limit_fails_with_its_coordinates_and_colours(bitmap):
    # Cell (2, 1): black background plus white, red, cyan and blue.
    write_png(bitmap / "assets" / "title.png", picture(160, {(8, 9): "wrcb"}))

    assert_build_fails(bitmap, "assets/title.png", "cell (2, 1)", "(8, 8)-(11, 15)",
                       "too many colours", "black, white, red, cyan, blue", "Hardware Limit")


def test_a_hires_cell_over_its_colour_limit_fails_with_its_coordinates_and_colours(bitmap):
    write_png(bitmap / "assets" / "title.png", picture(320, {(319, 199): "r", (318, 192): "w"}))
    configure(bitmap, 'mode = "hires"\nfile = "assets/title.png"\nscreen = "$0c00"')

    assert_build_fails(bitmap, "cell (39, 24)", "(312, 192)-(319, 199)",
                       "black, white, red", "a hires cell has 2 colours")


MULTICOLOUR = 'mode = "multicolour"\nfile = "assets/title.png"\n'


def test_a_bitmap_on_the_character_rom_shadow_fails_with_the_rule_named(bitmap):
    write_png(bitmap / "assets" / "title.png", picture(160))
    configure(bitmap, MULTICOLOUR + 'screen = "$a400"', layout='vic_bank = 2\ntitle = "$8000"')

    assert_build_fails(bitmap, "title ($8000-$9f3f)", "character ROM shadow ($9000-$9fff)")


def test_screen_data_outside_the_active_vic_bank_fails_with_the_rule_named(bitmap):
    write_png(bitmap / "assets" / "title.png", picture(160))
    configure(bitmap, MULTICOLOUR + 'screen = "$4400"')

    assert_build_fails(bitmap, "title_screen ($4400-$47e7)", "outside the active VIC bank 0")


def test_colour_data_overlapping_another_region_fails_with_both_named(bitmap):
    write_png(bitmap / "assets" / "title.png", picture(160))
    configure(bitmap, MULTICOLOUR + 'screen = "$0c00"\ncolours = "$0c00"')

    assert_build_fails(bitmap, "title_screen ($0c00-$0fe7)", "title_colours ($0c00-$0fe7)", "overlap")


def test_a_bitmap_off_an_8k_boundary_fails(bitmap):
    write_png(bitmap / "assets" / "title.png", picture(160))
    configure(bitmap, MULTICOLOUR + 'screen = "$0c00"', layout='title = "$2400"')

    assert_build_fails(bitmap, "title at $2400", "8K boundary")


def test_a_hires_png_builds_and_displays_correctly(bitmap):
    drawn = [[checkerboard(x, y) for x in range(320)] for y in range(200)]
    write_png(bitmap / "assets" / "title.png", ["".join(row) for row in drawn])
    configure(bitmap, 'mode = "hires"\nfile = "assets/title.png"\nscreen = "$0c00"')

    result = c64("test", "bitmap.scenario_title_is_shown", cwd=bitmap)

    assert result.returncode == 0, result.stdout + result.stderr
    shown = screen_of(bitmap / "build" / "test" / "bitmap.scenario_title_is_shown" / "title.png")
    # VICE draws with its own RGB values, so each PNG colour must become one screen colour,
    # and different PNG colours different screen colours, at every pixel.
    seen = {}
    for y in range(200):
        for x in range(320):
            assert seen.setdefault(drawn[y][x], shown[y][x]) == shown[y][x], (x, y)
    assert len(set(seen.values())) == len(seen) == 7, seen


def test_a_multicolour_png_builds_and_a_scenario_showing_it_matches_its_golden(bitmap):
    # The fixture's Golden was written by `c64 golden` from this picture and checked
    # with the hires test's colour-for-colour rule (each C64 pixel two screen pixels wide).
    write_png(bitmap / "assets" / "title.png",
              ["".join(stripes(x, y) for x in range(160)) for y in range(200)])

    result = c64("test", "bitmap.scenario_title_matches_its_golden", cwd=bitmap)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pass  bitmap.scenario_title_matches_its_golden" in result.stdout
