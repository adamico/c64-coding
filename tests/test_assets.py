"""Assets: `c64 build` converts PNGs into C64 data placed by the Layout, under the Hardware Limits."""
import pytest

from conftest import c64, copy_app
from pictures import write_png

BALL = [
    "rrrrrrrr........",
    "r.......r......r",
]


@pytest.fixture
def sprites(tmp_path):
    app = copy_app("sprites", tmp_path)
    write_png(app / "assets" / "ball.png", BALL)
    return app


def test_a_sprite_png_becomes_data_a_scenario_reads_by_label(sprites):
    result = c64("test", cwd=sprites)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pass  sprites.scenario_ball_data_is_at_its_label" in result.stdout
    assert "pass  sprites.scenario_sprite_0_points_at_the_ball" in result.stdout


def memory(app, label, length):
    """`length` bytes of the built program at `label`, read from the .prg via the VICE label file."""
    from c64 import read_symbols

    name = app.name
    prg = (app / "build" / f"{name}.prg").read_bytes()
    address = read_symbols(app / "build" / f"{name}.lbl")[label]
    load = prg[0] | prg[1] << 8
    return prg[2 + address - load:2 + address - load + length]


def configure(app, sprites_table, layout='sprites = "$2000"', extra=""):
    """Replace the fixture's [layout] and [assets.sprites] settings."""
    (app / "c64.toml").write_text(
        '[app]\nname = "sprites"\n\n[tools]\n64tass = "1.60.3243"\n\n'
        f"[layout]\n{layout}\n\n[assets.sprites]\nkind = \"sprites\"\n{sprites_table}\n{extra}"
    )


def test_asset_labels_are_in_the_vice_label_file_and_constants_reach_the_code(sprites):
    write_png(sprites / "assets" / "ghost.png", ["gwr.rrgw"])
    configure(sprites, 'mode = "multicolour"\ncolours = ["dark grey", "white"]\n'
                       'files = ["assets/ball.png", { path = "assets/ghost.png", frames = 2 }]')
    with open(sprites / "src" / "main.asm", "a") as f:
        f.write("seen    .byte ghost_frames, ghost_pointer, ghost_colour\n"
                "        .byte sprites_multicolour1, sprites_multicolour2\n")
    write_png(sprites / "assets" / "ball.png", ["r.r", "rr."])

    result = c64("build", cwd=sprites)

    assert result.returncode == 0, result.stderr
    labels = (sprites / "build" / "sprites.lbl").read_text()
    for line in ("al 2000 .sprites", "al 2000 .ball", "al 2040 .ghost", "al 2040 .ghost_frame0",
                 "al 2080 .ghost_frame1", "al 20c0 .sprites_end"):
        assert line in labels, labels
    # multicolour pairs: 00 transparent, 01 $d025 (dark grey), 10 own (red), 11 $d026 (white)
    assert memory(sprites, "ball", 64) == bytes([0b10_00_10_00, 0, 0, 0b10_10_00_00]) + bytes(60)
    assert memory(sprites, "ghost_frame0", 64) == bytes([0b01_11_10_00]) + bytes(63)
    assert memory(sprites, "ghost_frame1", 64) == bytes([0b10_10_01_11]) + bytes(63)
    assert memory(sprites, "seen", 5) == bytes([2, 0x2040 // 64, 2, 11, 1])


def assert_build_fails(app, *fragments):
    result = c64("build", cwd=app)
    assert result.returncode != 0, result.stdout
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr
    assert not (app / "build" / "sprites.prg").exists()
    return result.stderr


def test_an_off_palette_colour_fails_with_the_file_coordinates_and_colour(sprites):
    write_png(sprites / "assets" / "ball.png", ["rrr", "r.x"], colours={"x": (0x12, 0x34, 0x56)})

    assert_build_fails(sprites, "assets/ball.png", "frame 0", "(2, 1)", "#123456",
                       "not in the C64 palette")


def test_too_many_colours_fail_with_the_colours_named(sprites):
    write_png(sprites / "assets" / "ball.png", ["rr", ".b"])

    assert_build_fails(sprites, "assets/ball.png", "frame 0", "too many colours",
                       "red at (0, 0)", "blue at (1, 1)")


def test_a_multicolour_frame_has_one_colour_besides_the_shared_ones(sprites):
    write_png(sprites / "assets" / "ball.png", ["gw", "..", "rb"])
    configure(sprites, 'mode = "multicolour"\ncolours = ["dark grey", "white"]\n'
                       'files = ["assets/ball.png"]')

    assert_build_fails(sprites, "assets/ball.png", "too many colours",
                       "red at (0, 2)", "blue at (1, 2)")


def test_an_oversized_frame_fails_with_the_limit_named(sprites):
    write_png(sprites / "assets" / "ball.png", ["r" * 25] * 21)

    assert_build_fails(sprites, "assets/ball.png", "25x21", "24x21")


def test_a_frame_too_tall_in_a_strip_fails_with_the_limit_named(sprites):
    write_png(sprites / "assets" / "ball.png", ["rr" * 12] * 22)
    configure(sprites, 'mode = "multicolour"\ncolours = ["dark grey", "white"]\n'
                       'files = [{ path = "assets/ball.png", frames = 2 }]')

    assert_build_fails(sprites, "assets/ball.png", "12x22", "12x21")


def test_overlapping_layout_regions_fail_with_both_regions_named(sprites):
    write_png(sprites / "assets" / "ghost.png", ["w"])
    configure(sprites, 'files = ["assets/ball.png", "assets/ghost.png"]',
              layout='sprites = "$2000"\nghosts = "$2040"',
              extra='\n[assets.ghosts]\nkind = "sprites"\nfiles = ["assets/ghost.png"]\n')

    assert_build_fails(sprites, "sprites ($2000-$207f)", "ghosts ($2040-$207f)", "overlap")


def test_a_region_on_the_code_fails_with_the_region_and_code_named(sprites):
    configure(sprites, 'files = ["assets/ball.png"]', layout='sprites = "$0800"')

    assert_build_fails(sprites, "sprites ($0800-$083f)", "overlaps the code ($0801-")
    assert not (sprites / "build" / "sprites.lbl").exists()


def test_sprites_outside_the_active_vic_bank_fail_with_the_rule_named(sprites):
    configure(sprites, 'files = ["assets/ball.png"]', layout='vic_bank = 1\nsprites = "$2000"')

    assert_build_fails(sprites, "sprites ($2000-$203f)", "outside the active VIC bank 1 ($4000-$7fff)")


def test_sprites_on_the_character_rom_shadow_fail_with_the_rule_named(sprites):
    configure(sprites, 'files = ["assets/ball.png"]', layout='vic_bank = 2\nsprites = "$9fc0"')

    assert_build_fails(sprites, "sprites ($9fc0-$9fff)", "character ROM shadow ($9000-$9fff)",
                       "VIC bank 2")


def test_sprites_in_another_bank_build_when_the_layout_selects_it(sprites):
    configure(sprites, 'files = ["assets/ball.png"]', layout='vic_bank = 1\nsprites = "$4000"')

    result = c64("build", cwd=sprites)

    assert result.returncode == 0, result.stderr
    assert memory(sprites, "ball", 3) == bytes([0xFF, 0x00, 0x00])


def test_generated_data_and_includes_go_to_the_build_output_only(sprites):
    before = {p for p in sprites.rglob("*")}

    result = c64("build", cwd=sprites)

    assert result.returncode == 0, result.stderr
    created = {p.relative_to(sprites) for p in sprites.rglob("*")} - {p.relative_to(sprites) for p in before}
    assert created, "the build wrote nothing"
    assert all(p.parts[0] == "build" for p in created), created
    include = (sprites / "build" / "assets" / "assets.asm").read_text()
    assert "ball_pointer = 128" in include
