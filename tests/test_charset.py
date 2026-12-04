"""Charsets: `c64 build` turns a PNG screen into a charset, a map and its colours."""
import pytest

from conftest import c64, copy_app
from pictures import write_png


def tiles(*cells):
    """PNG rows for cells of 8 rows each, laid side by side: each cell is a list of row strings."""
    return ["".join(cell[y] for cell in cells) for y in range(len(cells[0]))]


def diagonal(ink, paper="b", width=8):
    return [paper * y + ink + paper * (width - 1 - y) for y in range(8)]


def bar(ink, paper="b", width=8):
    return [ink * width] + [paper * width] * 7


@pytest.fixture
def charset(tmp_path):
    return copy_app("charset", tmp_path)


def memory(app, label, length):
    """`length` bytes of the built program at `label`, read from the .prg via the VICE label file."""
    from c64 import read_symbols

    prg = (app / "build" / "charset.prg").read_bytes()
    address = read_symbols(app / "build" / "charset.lbl")[label]
    load = prg[0] | prg[1] << 8
    return prg[2 + address - load:2 + address - load + length]


def configure(app, table, layout='level = "$2000"'):
    (app / "c64.toml").write_text(
        '[app]\nname = "charset"\n\n[tools]\n64tass = "1.60.3243"\n\n'
        f'[layout]\n{layout}\n\n[assets.level]\nkind = "charset"\nfile = "assets/level.png"\n{table}\n'
    )


def build(app):
    result = c64("build", cwd=app)
    assert result.returncode == 0, result.stderr
    return result


def test_repeated_cells_share_one_character_and_the_map_reproduces_the_image(charset):
    configure(charset, 'mode = "hires"\nbackground = "blue"')
    # The third cell is the first one's shape in another colour: same character, own colour.
    write_png(charset / "assets" / "level.png",
              tiles(diagonal("r"), bar("y"), diagonal("w"), bar("y")))

    build(charset)

    labels = (charset / "build" / "charset.lbl").read_text()
    for line in ("al 2000 .level", "al 2000 .level_charset", "al 2010 .level_map",
                 "al 2014 .level_colours", "al 2018 .level_end"):
        assert line in labels, labels
    assert memory(charset, "level_charset", 16) == bytes(
        [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01, 0xFF, 0, 0, 0, 0, 0, 0, 0])
    assert memory(charset, "level_map", 4) == bytes([0, 1, 0, 1])
    assert memory(charset, "level_colours", 4) == bytes([2, 7, 1, 7])  # red, yellow, white, yellow
    include = (charset / "build" / "assets" / "assets.asm").read_text()
    for line in ("level_width = 4", "level_height = 1", "level_characters = 2",
                 "level_d018 = 8", "level_background = 6", "level_mode_bits = 0"):
        assert line in include, include


def assert_build_fails(app, *fragments):
    result = c64("build", cwd=app)
    assert result.returncode != 0, result.stdout
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr
    assert not (app / "build" / "charset.prg").exists()


def test_a_png_needing_more_than_256_characters_fails_with_the_count_named(charset):
    configure(charset, 'mode = "hires"\nbackground = "blue"')
    # Cell n shows n in binary on its top two rows: 257 cells, 257 shapes.
    def shape(n):
        return [format(n & 0xFF, "08b").replace("0", "b").replace("1", "w"),
                format(n >> 8, "08b").replace("0", "b").replace("1", "w")] + ["b" * 8] * 6

    cells = [shape(n) for n in range(257)] + [shape(0)] * (280 - 257)
    rows = []
    for start in range(0, len(cells), 40):
        rows += tiles(*cells[start:start + 40])
    write_png(charset / "assets" / "level.png", rows)

    assert_build_fails(charset, "assets/level.png", "257 distinct characters", "256")


def test_a_cell_with_too_many_colours_fails_with_its_coordinates_and_colours(charset):
    configure(charset, 'mode = "hires"\nbackground = "blue"')
    clash = ["r" + "b" * 6 + "y"] + ["b" * 8] * 7  # red and yellow in one hires cell
    write_png(charset / "assets" / "level.png", tiles(bar("w"), clash) + tiles(bar("w"), bar("w")))

    assert_build_fails(charset, "assets/level.png", "cell (1, 0)", "too many colours",
                       "red at (8, 0)", "yellow at (15, 0)")


SKY = ["bbbb"] * 8
STAR = ["bbbb", "bybb", "ywyb", "bybb", "bbbb", "bbbb", "bbbb", "bbbb"]
BRICK = ["rrrg", "rrrg", "rrrg", "gggg", "rgrr", "rgrr", "rgrr", "gggg"]
GRASS = ["cbcb", "cccc", "gccc", "ggcg", "wggg", "gggg", "cgcg", "gggg"]


def scene():
    """A full 40x25 multicolour screen of a few repeated tiles: sky, stars, grass, bricks."""
    cells = []
    for row in range(25):
        for col in range(40):
            if row < 18:
                cells.append(STAR if (row * 7 + col * 3) % 11 == 0 else SKY)
            elif row == 18:
                cells.append(GRASS)
            else:
                cells.append(BRICK)
    rows = []
    for start in range(0, len(cells), 40):
        rows += tiles(*cells[start:start + 40])
    return rows


SCREEN = (32, 35)  # where the 320x200 display sits in a PAL screenshot


def test_a_scenario_using_the_charset_and_map_matches_its_golden(charset):
    write_png(charset / "assets" / "level.png", scene())

    result = c64("test", cwd=charset)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pass  screen.scenario_the_level_is_drawn" in result.stdout
    include = (charset / "build" / "assets" / "assets.asm").read_text()
    assert "level_characters = 4" in include, include


def test_the_golden_shows_the_picture_double_wide_inside_a_blue_border():
    # The Golden was written by `c64 golden`; this checks it independently of
    # the converter.  VICE renders the palette its own way, so each C64 colour
    # must appear as one RGB value of its own wherever the picture has it.
    from conftest import FIXTURES
    from c64 import png

    width, height, rows = png.decode(FIXTURES / "apps" / "charset" / "goldens" / "level.png")
    assert (width, height) == (384, 272)
    expected = [["b"] * width for _ in range(height)]
    for y, line in enumerate(scene()):
        for x, px in enumerate(line):
            expected[SCREEN[1] + y][SCREEN[0] + 2 * x:SCREEN[0] + 2 * x + 2] = [px, px]
    bpp = len(rows[0]) // width
    rendered, wrong = {}, []
    for y in range(height):
        for x in range(width):
            rgb = rows[y][x * bpp:x * bpp + 3]
            if rendered.setdefault(expected[y][x], rgb) != rgb:
                wrong.append((x, y))
    assert not wrong, f"{len(wrong)} pixels differ, first at {wrong[:5]}"
    assert len(set(rendered.values())) == len(rendered) == 6, rendered
