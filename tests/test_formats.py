"""Output formats: an App can ship as a D64 disk image or a cartridge, besides its .prg."""
from conftest import c64


def set_format(app, fmt):
    config = app / "c64.toml"
    config.write_text(config.read_text().replace("[app]\n", f'[app]\nformat = "{fmt}"\n', 1))


def test_without_a_format_only_the_prg_is_produced(hello):
    result = c64("build", cwd=hello)

    assert result.returncode == 0, result.stderr
    assert sorted(p.suffix for p in (hello / "build").iterdir()) == [".lbl", ".prg"]


def test_d64_output_builds_a_disk_image_that_scenarios_boot(hello):
    set_format(hello, "d64")

    built = c64("build", cwd=hello)
    tested = c64("test", "hello.scenario_stores_the_answer", cwd=hello)

    assert built.returncode == 0, built.stderr
    assert "build/hello.d64" in built.stdout
    assert (hello / "build" / "hello.d64").stat().st_size == 174848  # 35 tracks
    assert (hello / "build" / "hello.prg").is_file()
    assert tested.returncode == 0, tested.stdout + tested.stderr
    log = (hello / "build" / "test" / "hello.scenario_stores_the_answer.log").read_text()
    assert "hello.d64' as a disk image" in log


def test_an_unknown_format_fails_naming_the_choices(hello):
    set_format(hello, "tap")

    result = c64("build", cwd=hello)

    assert result.returncode != 0
    assert "format" in result.stderr and '"d64"' in result.stderr and '"crt"' in result.stderr
