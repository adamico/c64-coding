"""`c64 build`: assemble an App with its pinned 64tass into a .prg and a VICE label file."""
from conftest import c64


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
