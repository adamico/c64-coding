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
