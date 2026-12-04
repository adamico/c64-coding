"""Sound effects: `c64 build` compiles text tables for the Toolkit's sound-effect routine."""
import pytest

from conftest import c64, copy_app
from sids import write_sid


@pytest.fixture
def sfx(tmp_path):
    app = copy_app("sfx", tmp_path)
    write_sid(app / "assets" / "tune.sid")
    return app


def passes(app, *scenarios):
    result = c64("test", *scenarios, cwd=app)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_a_triggered_effect_drives_the_borrowed_voice_through_its_steps(sfx):
    passes(sfx, "sfx.scenario_the_borrowed_voice_follows_the_effects_steps")

    include = (sfx / "build" / "assets" / "assets.asm").read_text()
    assert "sfx_jump = 0" in include and "sfx_hit = 1" in include, include
    labels = (sfx / "build" / "sfx.lbl").read_text()
    for name in ("sfx_start", "sfx_update", "sfx_jump_data", "sfx_hit_data"):
        assert f".{name}\n" in labels, labels


def test_with_music_playing_the_effect_borrows_one_voice_and_hands_it_back(sfx):
    passes(sfx, "sfx.scenario_the_music_keeps_its_other_voices_and_gets_its_voice_back")


@pytest.mark.parametrize("line, problem", [
    ("    envelope 0 9 0", "envelope needs 4 values"),
    ("    wave     square", "wave must be one of triangle, sawtooth, pulse, noise"),
    ("    steps    A4 H4", "H4 is not a step"),
    ("    volume   15", "unknown setting 'volume'"),
])
def test_a_malformed_table_fails_with_the_file_line_and_problem_named(sfx, line, problem):
    table = sfx / "assets" / "effects.sfx"
    lines = table.read_text().splitlines()
    lines.insert(6, line)  # in effect jump, as line 7
    table.write_text("\n".join(lines) + "\n")

    result = c64("build", cwd=sfx)

    assert result.returncode != 0, result.stdout
    assert f"assets/effects.sfx:7: {problem}" in result.stderr, result.stderr
    assert not (sfx / "build" / "sfx.prg").exists()


def test_without_music_an_effect_plays_on_its_voice_and_then_releases_it(sfx):
    main = sfx / "src" / "main.asm"
    main.write_text(main.read_text().replace("WITH_MUSIC = 1", "WITH_MUSIC = 0"))
    toml = sfx / "c64.toml"
    toml.write_text(toml.read_text().replace('music = "$3000"\n', "").replace('music = "music"\n', "")
                    .replace('[assets.music]\nkind = "music"\nfiles = ["assets/tune.sid"]\n', ""))

    passes(sfx, "sfx.scenario_the_borrowed_voice_follows_the_effects_steps",
           "sfx.scenario_without_music_the_voice_is_released_after_the_effect")


def test_borrowing_from_music_needs_the_group_to_start_a_page(sfx):
    toml = sfx / "c64.toml"
    toml.write_text(toml.read_text().replace('sfx = "$3300"', 'sfx = "$3380"'))

    result = c64("build", cwd=sfx)

    assert result.returncode != 0, result.stdout
    assert "sfx group sfx at $3380" in result.stderr, result.stderr
    assert "such as $3400" in result.stderr, result.stderr
