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
