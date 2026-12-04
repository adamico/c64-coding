"""CharPad (.ctm) and SpritePad (.spd) files as Asset sources: the same data and labels as a PNG."""
import pytest

from conftest import c64, copy_app
from editors import write_ctm, write_spd
from pictures import write_png
from test_charset import bar, diagonal, tiles

DIAGONAL = [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
BAR = [0xFF, 0, 0, 0, 0, 0, 0, 0]
BLUE, RED, WHITE, YELLOW, GREY = 6, 2, 1, 7, 11


def charset_app(tmp_path, name, file, table=""):
    app = copy_app("charset", tmp_path / name)
    (app / "c64.toml").write_text(
        '[app]\nname = "charset"\n\n[tools]\n64tass = "1.60.3243"\n\n'
        f'[layout]\nlevel = "$2000"\n\n[assets.level]\nkind = "charset"\nfile = "{file}"\n{table}\n'
    )
    return app


def build(app):
    result = c64("build", cwd=app)
    assert result.returncode == 0, result.stderr
    return app


def outputs(app, name):
    """What code and Scenarios see of a build: the label file, the group's bytes, the include's definitions."""
    include = (app / "build" / "assets" / "assets.asm").read_text().splitlines()
    return ((app / "build" / f"{name}.lbl").read_text(),
            (app / "build" / "assets" / "level.bin").read_bytes()
            if name == "charset" else (app / "build" / "assets" / "sprites.bin").read_bytes(),
            [line for line in include if not line.startswith(";")])


def assert_build_fails(app, name, *fragments):
    result = c64("build", cwd=app)
    assert result.returncode != 0, result.stdout
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr
    assert not (app / "build" / f"{name}.prg").exists()


def test_a_charpad_tile_map_builds_the_same_charset_map_and_labels_as_a_png(tmp_path):
    # Two 2x1 tiles; the third char repeats the first's shape in another colour.
    ctm = charset_app(tmp_path, "ctm", "assets/level.ctm")
    write_ctm(ctm / "assets" / "level.ctm", [DIAGONAL, BAR, DIAGONAL], [0, 1], 2,
              colours=(BLUE, 0, 0, 1), method=2, attributes=[RED, YELLOW, WHITE],
              tiles=[[0, 1], [2, 1]], tile_size=(2, 1))
    png = charset_app(tmp_path, "png", "assets/level.png", 'background = "blue"')
    write_png(png / "assets" / "level.png", tiles(diagonal("r"), bar("y"), diagonal("w"), bar("y")))

    build(ctm)
    build(png)

    labels, data, include = outputs(ctm, "charset")
    for line in ("al 2000 .level_charset", "al 2010 .level_map", "al 2014 .level_colours",
                 "al 2018 .level_end"):
        assert line in labels, labels
    assert data == bytes(DIAGONAL + BAR + [0, 1, 0, 1] + [RED, YELLOW, WHITE, YELLOW])
    assert "level_background = 6" in include, include
    assert outputs(ctm, "charset") == outputs(png, "charset")


STAR = [0, 0x30, 0xEC, 0x30, 0, 0, 0, 0]  # multicolour pairs: 11 own colour, 10 $d023


def test_a_multicolour_charpad_file_gives_its_colours_and_mode_to_the_code(tmp_path):
    # One expanded 2x1 tile (star, sky) coloured multicolour yellow, stacked twice.
    app = charset_app(tmp_path, "ctm", "assets/level.ctm")
    write_ctm(app / "assets" / "level.ctm", [STAR, [0] * 8], [0, 0], 1,
              colours=(BLUE, GREY, WHITE, 0), method=1, multicolour=True,
              tiles=[[0, 1]], tile_size=(2, 1), expanded=True, tile_colours=[8 | YELLOW])

    build(app)

    labels, data, include = outputs(app, "charset")
    assert data == bytes(STAR + [0] * 8 + [0, 1, 0, 1] + [8 | YELLOW] * 4)
    for line in ("level_width = 2", "level_height = 2", "level_characters = 2",
                 "level_mode_bits = 16", "level_background = 6",
                 "level_multicolour1 = 11", "level_multicolour2 = 1"):
        assert line in include, include


def test_a_charpad_file_of_an_unsupported_version_fails_naming_the_file_and_version(tmp_path):
    app = charset_app(tmp_path, "ctm", "assets/level.ctm")
    write_ctm(app / "assets" / "level.ctm", [BAR], [0], 1, version=8)

    assert_build_fails(app, "charset", "assets/level.ctm", "version 8", "not supported", "5")


def test_a_truncated_charpad_file_fails_naming_the_file(tmp_path):
    app = charset_app(tmp_path, "ctm", "assets/level.ctm")
    write_ctm(app / "assets" / "level.ctm", [BAR, DIAGONAL], [0, 1, 1, 0], 2, cut=3)

    assert_build_fails(app, "charset", "assets/level.ctm", "malformed or truncated")


def test_a_charpad_map_using_a_missing_tile_fails_naming_the_cell(tmp_path):
    app = charset_app(tmp_path, "ctm", "assets/level.ctm")
    write_ctm(app / "assets" / "level.ctm", [BAR], [0, 0, 0, 3], 2, tiles=[[0]])

    assert_build_fails(app, "charset", "assets/level.ctm", "map cell (1, 1)", "tile 3")


def test_colour_settings_beside_a_charpad_file_fail_because_the_file_holds_them(tmp_path):
    app = charset_app(tmp_path, "ctm", "assets/level.ctm", 'mode = "multicolour"')
    write_ctm(app / "assets" / "level.ctm", [BAR], [0], 1)

    assert_build_fails(app, "charset", "[assets.level]", "mode comes from the CharPad file")


def sprites_app(tmp_path, name, table):
    app = copy_app("sprites", tmp_path / name)
    (app / "c64.toml").write_text(
        '[app]\nname = "sprites"\n\n[tools]\n64tass = "1.60.3243"\n\n'
        f'[layout]\nsprites = "$2000"\n\n[assets.sprites]\nkind = "sprites"\n{table}\n'
    )
    return app


def sprite(*rows):
    """63 bytes of sprite data starting with `rows` (3 bytes each)."""
    data = bytes(b for row in rows for b in row)
    return data + bytes(63 - len(data))


def test_a_spritepad_file_builds_frames_with_the_same_labels_as_a_png_strip(tmp_path):
    spd = sprites_app(tmp_path, "spd", 'files = ["assets/ball.spd"]')
    write_spd(spd / "assets" / "ball.spd",
              [(sprite([0x80, 0, 0]), RED, False), (sprite([0xFF, 0xFF, 0xFF]), RED, False)])
    png = sprites_app(tmp_path, "png", 'files = [{ path = "assets/ball.png", frames = 2 }]')
    write_png(png / "assets" / "ball.png", ["r" + "." * 23 + "r" * 24])

    build(spd)
    build(png)

    labels, data, include = outputs(spd, "sprites")
    for line in ("al 2000 .ball", "al 2000 .ball_frame0", "al 2040 .ball_frame1",
                 "al 2080 .sprites_end"):
        assert line in labels, labels
    assert data == bytes([0x80]) + bytes(63) + bytes([0xFF] * 3) + bytes(61)
    for line in ("ball_frames = 2", "ball_pointer = 128", "ball_colour = 2"):
        assert line in include, include
    assert outputs(spd, "sprites") == outputs(png, "sprites")


def test_a_multicolour_spritepad_file_gives_the_group_its_shared_colours(tmp_path):
    app = sprites_app(tmp_path, "spd", 'mode = "multicolour"\nfiles = ["assets/ball.spd"]')
    write_spd(app / "assets" / "ball.spd", [(sprite([0b01_11_10_00, 0, 0]), RED, True)],
              colours=(0, GREY, WHITE))

    build(app)

    labels, data, include = outputs(app, "sprites")
    assert data == bytes([0b01_11_10_00]) + bytes(63)
    for line in ("ball_colour = 2", "sprites_multicolour1 = 11", "sprites_multicolour2 = 1"):
        assert line in include, include


def test_a_spritepad_file_of_an_unsupported_version_fails_naming_the_file_and_version(tmp_path):
    app = sprites_app(tmp_path, "spd", 'files = ["assets/ball.spd"]')
    write_spd(app / "assets" / "ball.spd", [(sprite(), RED, False)], version=3)

    assert_build_fails(app, "sprites", "assets/ball.spd", "version 3", "not supported", "1")


def test_a_truncated_spritepad_file_fails_naming_the_file(tmp_path):
    app = sprites_app(tmp_path, "spd", 'files = ["assets/ball.spd"]')
    write_spd(app / "assets" / "ball.spd", [(sprite(), RED, False)] * 2, cut=10)

    assert_build_fails(app, "sprites", "assets/ball.spd", "malformed or truncated")


def test_a_multicolour_spritepad_sprite_in_a_hires_group_fails_naming_the_frame(tmp_path):
    app = sprites_app(tmp_path, "spd", 'files = ["assets/ball.spd"]')
    write_spd(app / "assets" / "ball.spd",
              [(sprite([0x80, 0, 0]), RED, False), (sprite([0x80, 0, 0]), RED, True)])

    assert_build_fails(app, "sprites", "assets/ball.spd", "frame 1 is multicolour", "hires")
