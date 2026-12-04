"""`c64 build`: assemble an App with its pinned 64tass into a .prg and a VICE label file."""
import tomllib
from pathlib import Path

from conftest import c64


def version():
    return tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text())["project"]["version"]


def test_builds_a_prg_and_a_vice_label_file(hello):
    result = c64("build", cwd=hello)

    assert result.returncode == 0, result.stderr
    prg = (hello / "build" / "hello.prg").read_bytes()
    assert prg[:2] == b"\x01\x08"  # loads at $0801, after the BASIC stub's address
    labels = (hello / "build" / "hello.lbl").read_text()
    assert ".answer" in labels and ".start" in labels


def test_an_assembly_error_fails_with_the_file_and_line(hello):
    (hello / "src" / "main.asm").write_text("        * = $0801\n\n        lda #\n")

    result = c64("build", cwd=hello)

    assert result.returncode != 0
    assert "src/main.asm:3:" in result.stderr
    assert "error" in result.stderr
    assert not (hello / "build" / "hello.prg").exists()


def test_an_app_pinning_another_toolkit_stops_with_how_to_match_it(hello):
    (hello / ".c64-toolkit").write_text("# the Toolkit this App builds with\nv9.9.9\n")

    for verb in ("build", "test", "run"):
        result = c64(verb, cwd=hello)

        assert result.returncode == 1, (verb, result.stdout)
        assert f"pins the c64 Toolkit v9.9.9 in .c64-toolkit, but this c64 is v{version()}" \
            in result.stderr, (verb, result.stderr)
        assert "uv tool install --force git+https://github.com/adamico/c64-coding@v9.9.9" \
            in result.stderr
        assert "c64 upgrade" in result.stderr
        assert not (hello / "build" / "hello.prg").exists()


def test_an_app_pinning_this_toolkit_builds(hello):
    (hello / ".c64-toolkit").write_text(f"v{version()}\n")

    result = c64("build", cwd=hello)

    assert result.returncode == 0, result.stderr
