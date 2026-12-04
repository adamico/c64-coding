"""Music: `c64 build` relocates .sid files to the Layout's address and labels their init and play."""
import pytest

from conftest import c64, copy_app
from sids import write_sid


@pytest.fixture
def music(tmp_path):
    app = copy_app("music", tmp_path)
    write_sid(app / "assets" / "tune.sid")
    return app


def place(app, address):
    """Move the music group to `address` in the fixture's Layout."""
    toml = app / "c64.toml"
    toml.write_text(toml.read_text().replace('music = "$3000"', f'music = "{address}"'))


def assert_build_fails(app, *fragments):
    result = c64("build", cwd=app)
    assert result.returncode != 0, result.stdout
    for fragment in fragments:
        assert fragment in result.stderr, result.stderr
    assert not (app / "build" / "music.prg").exists()
    return result.stderr


def test_a_file_that_is_not_a_sid_fails_with_the_file_named(music):
    (music / "assets" / "tune.sid").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(200))

    assert_build_fails(music, "assets/tune.sid", "not a .sid file")


def test_a_relocated_sid_plays_from_its_init_and_play_labels(music):
    result = c64("test", cwd=music)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "pass  music.scenario_sid_registers_change_as_it_plays" in result.stdout
    assert "pass  music.scenario_it_plays_what_it_was_composed_to_play" in result.stdout
    labels = (music / "build" / "music.lbl").read_text()
    for line in ("al 3000 .music", "al 3000 .tune", "al 3000 .tune_init", "al 3003 .tune_play"):
        assert line in labels, labels


def test_the_same_sid_relocated_to_another_address_also_plays(music):
    place(music, "$2000")

    result = c64("test", cwd=music)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 of 2 Scenarios passed" in result.stdout
    assert "al 2003 .tune_play" in (music / "build" / "music.lbl").read_text()


def test_a_music_region_overlapping_another_region_fails_the_build(music):
    (music / "c64.toml").write_text((music / "c64.toml").read_text().replace(
        'music = "$3000"', 'music = "$3000"\njingles = "$3100"') +
        '\n[assets.jingles]\nkind = "music"\nfiles = ["assets/tune.sid"]\n')

    assert_build_fails(music, "music ($3000-$3", "jingles ($3100-$3", "overlap")


def test_a_music_region_on_the_code_fails_the_build(music):
    place(music, "$0800")

    assert_build_fails(music, "music ($0800-$0", "overlaps the code ($0801-")


def test_a_tune_moves_by_whole_pages_so_an_address_off_its_page_offset_fails(music):
    place(music, "$3080")

    assert_build_fails(music, "assets/tune.sid", "$3080", "$1000", "ending in $00")


def test_the_include_names_each_tunes_songs_and_zero_page(music):
    with open(music / "src" / "main.asm", "a") as f:
        f.write("songs   .byte tune_songs, tune_start_song\n")

    result = c64("build", cwd=music)

    assert result.returncode == 0, result.stderr
    prg = (music / "build" / "music.prg").read_bytes()
    from c64 import read_symbols
    songs = read_symbols(music / "build" / "music.lbl")["songs"]
    assert prg[2 + songs - 0x0801:4 + songs - 0x0801] == bytes([2, 0])
    include = (music / "build" / "assets" / "assets.asm").read_text()
    assert "zero page $fb-$fe" in include


def test_a_player_the_relocator_cannot_follow_fails_rather_than_play_wrongly(music):
    write_sid(music / "assets" / "tune.sid", "halved")

    assert_build_fails(music, "assets/tune.sid", "relocated to $3000", "can't follow this player")


def test_music_placed_over_the_io_area_fails_with_the_rule_named(music):
    place(music, "$cf00")

    assert_build_fails(music, "music", "$cf00", "I/O ($d000-$dfff)")
